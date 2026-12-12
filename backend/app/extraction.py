"""Extraction of conditions, allergies, medicines and observations from a visit note
(MED-34, FR-17, FR-18).

The local language model (MED-28) proposes entities in a fixed JSON schema. A validation
layer around it guarantees what FR-17 asks for, whatever the model does:

- the answer always validates against the schema; an invalid answer is retried once and
  otherwise replaced by an empty list with the reason, never passed on;
- an entity whose words do not occur in the note is dropped, so the model cannot add a
  medicine or diagnosis that the doctor did not write (hallucination guard);
- negated mentions ("аллергии отрицает") are kept apart and never become suggestions.

Nothing here writes to the patient history: the result is a list of suggestions that
the doctor confirms, edits or rejects (FR-18, `POST /visits/{id}/entities`).
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

ENTITY_KINDS = ("condition", "allergy", "medication", "observation")

SCHEMA: dict = {
    "type": "object",
    "properties": {
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(ENTITY_KINDS)},
                    "text": {"type": "string"},
                    "dose": {"type": ["string", "null"]},
                    "frequency": {"type": ["string", "null"]},
                    "negated": {"type": "boolean"},
                },
                "required": ["kind", "text", "dose", "frequency", "negated"],
            },
        }
    },
    "required": ["entities"],
}

SYSTEM = """Ты помощник врача. Выпиши из текста приёма сущности четырёх видов:
- condition: диагнозы и хронические заболевания;
- allergy: аллергии и непереносимость лекарств (вещество или группа);
- medication: лекарства, которые пациент принимает или которые назначены, с дозой и кратностью;
- observation: важные данные осмотра (давление, температура, анализы).
Правила:
- text пиши так, как написано в тексте, не переводи и не исправляй;
- пиши только то, что есть в тексте, ничего не добавляй от себя;
- если что-то отрицается («аллергии отрицает», «не принимает»), ставь negated: true;
- если доза или кратность не указаны, ставь null;
- жалобы и симптомы («головная боль», «кашель», «изжога») не выписывай: это не condition;
- сокращения диагнозов (АГ, СД 2 типа, БА, ХОБЛ) — это condition;
- запись «На <лекарство> <реакция>» («На спиронолактон одышка») — это allergy на это
  лекарство, а не medication;
- ответ только JSON по схеме."""

EXAMPLES = [
    (
        "ХОБЛ. Беродуал 2 вдоха 3 р/д. Аллергии на лекарства отрицает. Сатурация 95%.",
        {
            "entities": [
                {
                    "kind": "condition",
                    "text": "ХОБЛ",
                    "dose": None,
                    "frequency": None,
                    "negated": False,
                },
                {
                    "kind": "medication",
                    "text": "Беродуал",
                    "dose": "2 вдоха",
                    "frequency": "3 р/д",
                    "negated": False,
                },
                {
                    "kind": "allergy",
                    "text": "Аллергии на лекарства",
                    "dose": None,
                    "frequency": None,
                    "negated": True,
                },
                {
                    "kind": "observation",
                    "text": "Сатурация 95%",
                    "dose": None,
                    "frequency": None,
                    "negated": False,
                },
            ]
        },
    ),
    (
        "На аспирин крапивница. Пьёт но-шпу при болях, от ибупрофена отказалась.",
        {
            "entities": [
                {
                    "kind": "allergy",
                    "text": "аспирин",
                    "dose": None,
                    "frequency": None,
                    "negated": False,
                },
                {
                    "kind": "medication",
                    "text": "но-шпу",
                    "dose": None,
                    "frequency": "при болях",
                    "negated": False,
                },
                {
                    "kind": "medication",
                    "text": "ибупрофена",
                    "dose": None,
                    "frequency": None,
                    "negated": True,
                },
            ]
        },
    ),
]


def build_prompt(note: str) -> str:
    shots = "\n\n".join(
        f"Текст: {text}\nОтвет: {json.dumps(answer, ensure_ascii=False)}"
        for text, answer in EXAMPLES
    )
    return f"Примеры:\n\n{shots}\n\nТекст: {note.strip()}\nОтвет:"


@dataclass(frozen=True)
class Entity:
    kind: str
    text: str
    dose: str | None
    frequency: str | None
    negated: bool


@dataclass
class Extraction:
    """What the doctor is shown. `entities` are the suggestions, never applied."""

    entities: list[Entity] = field(default_factory=list)
    negated: list[Entity] = field(default_factory=list)
    dropped: list[Entity] = field(default_factory=list)  # not found in the note
    model: str = ""
    seconds: float = 0.0
    attempts: int = 0
    # Empty when the model answered validly; otherwise why no suggestions are given.
    error: str | None = None


def validate(answer: object) -> list[Entity] | None:
    """The entities if the answer matches SCHEMA exactly, otherwise None."""
    if not isinstance(answer, dict) or set(answer) != {"entities"}:
        return None
    items = answer["entities"]
    if not isinstance(items, list):
        return None
    entities = []
    for item in items:
        if not isinstance(item, dict):
            return None
        if set(item) != {"kind", "text", "dose", "frequency", "negated"}:
            return None
        if item["kind"] not in ENTITY_KINDS or not isinstance(item["negated"], bool):
            return None
        if not isinstance(item["text"], str) or not item["text"].strip():
            return None
        for key in ("dose", "frequency"):
            if item[key] is not None and not isinstance(item[key], str):
                return None
        entities.append(
            Entity(
                kind=item["kind"],
                text=item["text"].strip()[:300],
                dose=(item["dose"] or "").strip()[:100] or None,
                frequency=(item["frequency"] or "").strip()[:100] or None,
                negated=item["negated"],
            )
        )
    return entities


def _words(text: str) -> list[str]:
    return re.findall(r"[0-9a-zа-я]+", text.casefold().replace("ё", "е"))


def occurs_in(text: str, note: str) -> bool:
    """True when the entity is written in the note.

    Russian words change their endings ("ибупрофена", "ибупрофен"), so a word counts as
    present when the note has a word with the same beginning (all but the last two
    letters, at least four). Every word of the entity must be present.
    """
    note_words = _words(note)
    for word in _words(text):
        stem = word if len(word) <= 4 else word[: max(4, len(word) - 2)]
        if not any(candidate.startswith(stem) for candidate in note_words):
            return False
    return bool(_words(text))


Chat = Callable[[str, str, dict], str]


def extract(note: str, chat: Chat, *, model: str = "", retries: int = 1) -> Extraction:
    """Ask the model, validate, and keep only entities written in the note."""
    result = Extraction(model=model)
    started = time.perf_counter()
    entities = None
    for attempt in range(1 + retries):
        result.attempts = attempt + 1
        try:
            answer = json.loads(chat(SYSTEM, build_prompt(note), SCHEMA))
        except (json.JSONDecodeError, TypeError):
            answer = None
        except ModelUnavailable as error:
            result.error = str(error)
            break
        entities = validate(answer)
        if entities is not None:
            result.error = None
            break
        result.error = "The model answer did not match the schema"
    result.seconds = time.perf_counter() - started
    if entities is None:
        return result

    seen: set[tuple[str, str]] = set()
    for entity in entities:
        key = (entity.kind, entity.text.casefold())
        if key in seen:
            continue
        seen.add(key)
        if not occurs_in(entity.text, note):
            result.dropped.append(entity)
        elif entity.negated:
            result.negated.append(entity)
        else:
            result.entities.append(entity)
    return result


class ModelUnavailable(RuntimeError):
    """The local model server cannot be reached; the doctor enters entities by hand."""


# Hosts that keep the note on this machine: loopback, and the Mac host as seen from a
# Docker container (docs/llm/MED-28-local-model.md). OLLAMA_ALLOWED_HOSTS adds others.
LOCAL_MODEL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "host.docker.internal"})


def check_local_model_url(url: str, extra_hosts: str = "") -> None:
    """Refuse a model URL outside this machine, so a note is never sent elsewhere (NFR-08)."""
    allowed = LOCAL_MODEL_HOSTS | {h.strip().lower() for h in extra_hosts.split(",") if h.strip()}
    host = (urlsplit(url).hostname or "").lower()
    if host not in allowed:
        raise ModelUnavailable(
            f"The model URL host {host or '(none)'!r} is not local; visit notes stay on this "
            "machine (NFR-08)."
        )


def post_to_local_model(
    url: str, path: str, body: dict, timeout: float, extra_hosts: str = ""
) -> dict:
    """POST to the local model server and return its JSON object.

    trust_env=False: HTTP_PROXY and similar settings would send the note to a proxy,
    even for 127.0.0.1 when NO_PROXY is not set (NFR-08).
    """
    check_local_model_url(url, extra_hosts)
    try:
        with httpx.Client(timeout=timeout, trust_env=False) as client:
            response = client.post(f"{url.rstrip('/')}{path}", json=body)
    except httpx.HTTPError as error:
        raise ModelUnavailable(f"The language model is not reachable: {error}") from error
    if response.status_code != 200:
        raise ModelUnavailable(f"The language model answered {response.status_code}")
    try:
        data = response.json()
    except ValueError as error:
        raise ModelUnavailable("The language model did not answer with JSON") from error
    if not isinstance(data, dict) or data.get("error"):
        raise ModelUnavailable("The language model gave an unusable answer")
    return data


def ollama_chat(url: str, model: str, timeout: float = 120.0, extra_hosts: str = "") -> Chat:
    """A `Chat` that calls a local Ollama server with the JSON schema as format."""

    def chat(system: str, prompt: str, schema: dict) -> str:
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "format": schema,
            "stream": False,
            "think": False,
            "keep_alive": "30m",
            "options": {"temperature": 0, "num_predict": 800, "num_ctx": 4096, "seed": 42},
        }
        data = post_to_local_model(url, "/api/chat", body, timeout, extra_hosts)
        message = data.get("message")
        return message.get("content", "") if isinstance(message, dict) else ""

    return chat


# ------------------------------------------------------------- mapping to the chart

ENTRY_KIND = {
    "condition": "condition",
    "allergy": "allergy",
    "medication": "medication",
    "observation": "note",
}

# Words for drug groups that patients and doctors use for allergies (FR-23).
ALLERGY_GROUPS = {
    "пеницилл": "penicillin",
    "цефалоспорин": "cephalosporin",
    "макролид": "macrolide",
    "нпвс": "nsaid",
    "нпвп": "nsaid",
    "фторхинолон": "fluoroquinolone",
    "статин": "statin",
    "сульфаниламид": "sulfonamide",
}


def normalise(text: str) -> str:
    return " ".join(_words(text))


# Endings of Russian nouns, so "варфарина" and "Сумамеда" match their names but
# "Аторика" (etoricoxib) does not match "Аторис" and "Тералиджен" does not match "Тералив".
CASE_ENDINGS = (
    "", "а", "я", "у", "ю", "ом", "ем", "ой", "ей", "ою", "ею", "е", "и", "ы",
    "ов", "ев", "ам", "ям", "ами", "ями", "ах", "ях",
)  # fmt: skip
# Words that mark a combination product ("Нурофен Плюс", "Ко-Диротон", "Энап-Н",
# "ибупрофен + парацетамол"). Such a product holds more than one substance.
COMBINATION_WORDS = frozenset(
    {"плюс", "plus", "ко", "co", "н", "h", "нл", "hl", "нд", "hd", "комби", "combi", "дуо", "duo"}
    | {"композитум", "compositum"}
)


def _same_word(word: str, name_word: str) -> bool:
    """`word` is `name_word` itself or with a Russian case ending."""
    if len(name_word) <= 2:
        return word == name_word
    stems = {name_word}
    if name_word[-1] in "аяоеиыйь":
        stems.add(name_word[:-1])
    return any(word == stem + ending for stem in stems for ending in CASE_ENDINGS)


def match_drug(text: str, names: dict[str, int]) -> int | None:
    """The drug whose brand or generic name is written in `text`.

    `names` maps normalised names (drug_names table) to drug ids. A name matches when
    each of its words is written in the text, as it is or with a case ending, so
    "нурофена" and "Нурофен форте" both match "нурофен". The longest name wins. The
    names come from `app.drug_names` (MED-31).

    A combination product is left unmapped (None), so it is shown as not recognised
    instead of silently losing one of its substances: the text has a combination word
    or "+", or it names two different substances.
    """
    words = _words(text)
    if "+" in text or COMBINATION_WORDS.intersection(words):
        return None
    found = [
        (name, drug_id)
        for name, drug_id in names.items()
        if name.split() and all(any(_same_word(w, p) for w in words) for p in name.split())
    ]
    # A name inside a longer matched name ("нурофен" in "нурофен форте") is the same product.
    found = [
        (name, drug_id)
        for name, drug_id in found
        if not any(other != name and set(name.split()) < set(other.split()) for other, _ in found)
    ]
    if len({drug_id for _, drug_id in found}) != 1:
        return None
    return max(found, key=lambda item: len(item[0]))[1]


# Drugs whose names start like a group word but are not in that group.
NOT_GROUP_WORDS = ("пеницилламин",)


def match_group(text: str) -> str | None:
    """The drug class of an allergy written as a group ("на пенициллины").

    A group word must start a word of the text, so "нистатин" is not a statin, and
    names in NOT_GROUP_WORDS ("пеницилламин") are never a group.
    """
    for word in _words(text):
        if word.startswith(NOT_GROUP_WORDS):
            continue
        for stem, cls in ALLERGY_GROUPS.items():
            if word.startswith(stem):
                return cls
    return None
