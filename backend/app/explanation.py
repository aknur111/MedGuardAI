"""Explanations of alerts from label passages (MED-33, FR-32, NFR-03).

The alert itself comes from the Drug Safety Engine and never changes here. This module
only adds a short text for the doctor:

1. label passages of the two substances are retrieved (pgvector, MED-29) and kept only
   if they are close to the alert and, for an interaction, name the other substance or
   its group: that is the evidence;
2. the local model writes one to three Russian sentences; each sentence names the
   passage it relies on and copies the words of that passage it rests on (`quote`);
3. every sentence is checked without the model: the quote must really be in the cited
   passage, the sentence must be close in meaning to the quote, it may not bring in
   another medicine, a number that is not in the sources, or a reassurance that
   contradicts the alert. Sentences that fail are dropped;
4. if no passage is found, the model is not available, its answer is invalid, or no
   sentence citing a label passage survives, the doctor sees the rule text instead.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

from app.extraction import Chat, ModelUnavailable, occurs_in
from app.knowledge import US_NAMES

MAX_DISTANCE = 0.55  # cosine distance between the alert and a passage (bge-m3)
MIN_SIMILARITY = 0.45  # cosine similarity between a sentence and its quote (bge-m3)
MIN_QUOTE = 20  # characters
PASSAGES = 3  # passages given to the model
CANDIDATES = 8  # passages retrieved before the evidence filter

# An interaction is explained only from the parts of a label that speak about other
# medicines: a warning elsewhere can name a second drug only to compare with it.
INTERACTION_SECTIONS = ("drug_interactions", "boxed_warning", "contraindications")

# Words that let a passage of one label count as evidence about the other substance.
GROUP_WORDS: dict[str, tuple[str, ...]] = {
    "warfarin": ("warfarin", "anticoagulant", "coumarin", "vitamin k antagonist"),
    "apixaban": ("apixaban", "anticoagulant", "factor xa"),
    "rivaroxaban": ("rivaroxaban", "anticoagulant", "factor xa"),
    "ibuprofen": ("ibuprofen", "nsaid", "anti-inflammatory"),
    "naproxen": ("naproxen", "nsaid", "anti-inflammatory"),
    "diclofenac": ("diclofenac", "nsaid", "anti-inflammatory"),
    "paracetamol": ("acetaminophen", "paracetamol"),
    "lisinopril": ("lisinopril", "ace inhibitor", "renin-angiotensin"),
    "enalapril": ("enalapril", "ace inhibitor", "renin-angiotensin"),
    "losartan": ("losartan", "angiotensin receptor blocker", "arb", "renin-angiotensin"),
    "valsartan": ("valsartan", "angiotensin receptor blocker", "arb", "renin-angiotensin"),
    "spironolactone": ("spironolactone", "potassium-sparing", "aldosterone antagonist"),
    "amoxicillin": ("amoxicillin", "penicillin"),
    "cefuroxime": ("cefuroxime", "cephalosporin"),
    "azithromycin": ("azithromycin", "macrolide"),
    "clarithromycin": ("clarithromycin", "macrolide", "cyp3a4 inhibitor", "strong cyp3a"),
    "ciprofloxacin": ("ciprofloxacin", "fluoroquinolone", "quinolone"),
    "levofloxacin": ("levofloxacin", "fluoroquinolone", "quinolone"),
    "atorvastatin": ("atorvastatin", "statin", "hmg-coa"),
    "simvastatin": ("simvastatin", "statin", "hmg-coa"),
    "omeprazole": ("omeprazole", "proton pump inhibitor", "ppi"),
    "cetirizine": ("cetirizine", "antihistamine", "cns depressant"),
    "metformin": ("metformin", "biguanide"),
    "levothyroxine": ("levothyroxine", "thyroid hormone"),
    "carbamazepine": ("carbamazepine", "cyp3a4 inducer", "strong cyp3a4 inducer"),
    "sertraline": ("sertraline", "ssri", "serotonin"),
    "salbutamol": ("albuterol", "salbutamol", "beta-agonist", "beta2-agonist"),
}

# A sentence that says the combination is fine contradicts the alert (NFR-03).
REASSURANCE = (
    "безопасн",
    "не опасн",
    "без риска",
    "не представляет",
    "можно спокойно",
    "взаимодействия нет",
    "взаимодействие отсутств",
    "нет взаимодейств",
    "нет клинически значим",
    "не взаимодейств",
    "незначим",
    "не имеет клинического значения",
)

# Russian generic names, so that a sentence naming another medicine in Russian is caught
# by the same filter in the API as in the evaluation (ai/eval/notes.py, RU_GENERIC).
RUSSIAN_NAMES = {
    "warfarin": "варфарин",
    "apixaban": "апиксабан",
    "rivaroxaban": "ривароксабан",
    "ibuprofen": "ибупрофен",
    "naproxen": "напроксен",
    "diclofenac": "диклофенак",
    "lisinopril": "лизиноприл",
    "enalapril": "эналаприл",
    "losartan": "лозартан",
    "valsartan": "валсартан",
    "spironolactone": "спиронолактон",
    "amoxicillin": "амоксициллин",
    "cefuroxime": "цефуроксим",
    "azithromycin": "азитромицин",
    "clarithromycin": "кларитромицин",
    "ciprofloxacin": "ципрофлоксацин",
    "levofloxacin": "левофлоксацин",
    "atorvastatin": "аторвастатин",
    "simvastatin": "симвастатин",
    "omeprazole": "омепразол",
    "paracetamol": "парацетамол",
    "cetirizine": "цетиризин",
    "metformin": "метформин",
    "levothyroxine": "левотироксин",
    "carbamazepine": "карбамазепин",
    "sertraline": "сертралин",
    "salbutamol": "сальбутамол",
}

# A sentence that tells the doctor to avoid the combination is a clinical instruction. The
# quote it relies on must itself give that instruction: a pointer such as "Refer to the
# Contraindications section" is not one (alert 98, omeprazole + clarithromycin, which are
# prescribed together against H. pylori).
DIRECTIVE_CLAIM = (
    "избег",
    "противопоказ",
    "отмен",
    "прекрат",
    "прекращ",
    "не принима",
    "не назнач",
    "не применя",
    "не сочета",
    "не следует",
    "не рекоменд",
    "нельзя",
    "запрещ",
    "недопуст",
)
DIRECTIVE_SOURCE = re.compile(
    r"\bavoid|\bcontraindicated\b|\bdo not\b|\bshould not\b|\bmust not\b"
    r"|\bdiscontinu|\bstop\b|\bwithdraw"
    r"|\bnot (?:be )?(?:recommended|used|given|coadministered|administered|taken)\b"
    + "".join(f"|{stem}" for stem in DIRECTIVE_CLAIM)
)

SCHEMA: dict = {
    "type": "object",
    "properties": {
        "sentences": {
            "type": "array",
            "minItems": 1,
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "passage": {"type": "integer"},
                    "quote": {"type": "string"},
                },
                "required": ["text", "passage", "quote"],
            },
        }
    },
    "required": ["sentences"],
}

SYSTEM = """Ты помогаешь врачу понять предупреждение системы проверки назначений.
Предупреждение уже выдано правилом, его уровень менять нельзя.
Напиши от одного до трёх коротких предложений по-русски: почему сочетание опасно и что
сделать. Опирайся только на пронумерованные фрагменты инструкций ниже (0 — текст правила).
Для каждого предложения укажи номер фрагмента (passage) и скопируй из него дословно
слова, на которых предложение основано (quote, на языке фрагмента, не меньше 5 слов).
Хотя бы одно предложение должно опираться на фрагмент инструкции (номер 1 и больше),
а не только на текст правила.
Не переноси сказанное об одном лекарстве на другое или на всю группу: если фрагмент
говорит о варфарине, не пиши этого о другом антикоагулянте.
Не добавляй других лекарств, чисел и фактов, которых нет во фрагментах.
Названия лекарств пиши по-русски. Не пиши, что сочетание безопасно.
Ответ только JSON по схеме."""


@dataclass(frozen=True)
class AlertFacts:
    """What the engine decided; the explanation may describe it, never change it."""

    kind: str
    level: str
    proposed: str  # ingredient
    conflicting: str  # ingredient, group or condition, as in the alert
    other: str | None  # second ingredient of an interaction, if any
    mechanism: str
    recommendation: str
    # True when the rule only gives the source's rating (DDInter without curated text):
    # then it says nothing the model could explain from, and is not offered to it.
    generic_rule: bool = False

    @property
    def rule_text(self) -> str:
        return f"{self.mechanism} {self.recommendation}".strip()


@dataclass(frozen=True)
class Passage:
    text: str
    id: int | None = None
    ingredient: str = ""
    section: str = ""
    source: str = ""
    url: str | None = None
    distance: float = 0.0


@dataclass
class Sentence:
    text: str
    passage: int
    quote: str
    problem: str | None = None  # why it was dropped


@dataclass
class Explanation:
    text: str
    mode: str  # "generated" or "fallback"
    reason: str | None = None  # why the rule text is shown instead
    cited: list[Passage] = field(default_factory=list)
    sentences: list[Sentence] = field(default_factory=list)
    model: str = ""
    seconds: float = 0.0
    evidence: list[Passage] = field(default_factory=list)  # what the model was given
    unavailable: bool = False  # the model could not be reached: worth trying again later


Similarity = Callable[[str, str], float]


def fallback(alert: AlertFacts, reason: str, **extra) -> Explanation:
    return Explanation(text=alert.rule_text, mode="fallback", reason=reason, **extra)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def names_any(text: str, words: Iterable[str]) -> bool:
    """True when `text` names one of `words` as a word, plural allowed: "arb" is found in
    "ARBs" but not in "carbamazepine", "statin" in "statins" but not in "nystatin"."""
    plain = _plain(text)
    return any(re.search(rf"(?<![\w-]){re.escape(word)}(?:s|es)?(?![\w])", plain) for word in words)


def evidence(
    alert: AlertFacts, passages: Iterable[Passage], max_distance: float = MAX_DISTANCE
) -> list[Passage]:
    """The retrieved passages that can support an explanation of this alert."""
    kept = []
    for passage in passages:
        if passage.distance > max_distance:
            continue
        if alert.other and passage.section and passage.section not in INTERACTION_SECTIONS:
            continue
        if alert.other:
            # A passage of one label must speak about the other substance or its group.
            target = alert.other if passage.ingredient == alert.proposed else alert.proposed
            if not names_any(passage.text, GROUP_WORDS.get(target, (target,))):
                continue
        kept.append(passage)
    return kept[:PASSAGES]


def build_prompt(alert: AlertFacts, passages: list[Passage]) -> str:
    lines = [
        f"Предупреждение: {alert.level}, {alert.kind}.",
        f"Назначаемое лекарство: {alert.proposed}. Конфликт: {alert.conflicting}.",
        "",
    ]
    if not alert.generic_rule:
        lines.append(f"Фрагмент 0 (текст правила): {alert.rule_text}")
    for number, passage in enumerate(passages, 1):
        lines.append(
            f"Фрагмент {number} (инструкция {passage.ingredient}, {passage.section}): "
            f"{passage.text}"
        )
    return "\n".join(lines)


def parse(answer: str) -> list[Sentence] | None:
    """Sentences of a schema-valid answer, or None."""
    try:
        data = json.loads(answer)
    except (TypeError, json.JSONDecodeError):
        return None
    items = data.get("sentences") if isinstance(data, dict) else None
    if not isinstance(items, list) or not 1 <= len(items) <= 3:
        return None
    sentences = []
    for item in items:
        if not isinstance(item, dict):
            return None
        text, number, quote = item.get("text"), item.get("passage"), item.get("quote")
        if not (isinstance(text, str) and isinstance(quote, str)) or type(number) is not int:
            return None
        if not text.strip():
            return None
        sentences.append(Sentence(text.strip(), number, quote.strip()))
    return sentences


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def problem_of(
    sentence: Sentence,
    alert: AlertFacts,
    passages: list[Passage],
    names: dict[str, str],
    similarity: Similarity | None,
) -> str | None:
    """Why the sentence is not supported by its source, or None if it is."""
    sources = [alert.rule_text] + [p.text for p in passages]
    if not 0 <= sentence.passage < len(sources):
        return "cites a passage that was not given"
    if sentence.passage == 0 and alert.generic_rule:
        return "cites the general rating, not a passage"
    source = sources[sentence.passage]
    quote = _plain(sentence.quote)
    if len(quote) < MIN_QUOTE or quote not in _plain(source):
        return "the quote is not in the cited passage"
    lowered = sentence.text.casefold()
    if any(word in lowered for word in REASSURANCE):
        return "says the combination is safe"
    if any(stem in lowered for stem in DIRECTIVE_CLAIM) and not DIRECTIVE_SOURCE.search(quote):
        return "tells to avoid the combination, but the quote does not"
    if alert.other and sentence.passage >= 1:
        # The words relied on must themselves speak about the other medicine: a warfarin
        # statement in an ibuprofen label does not explain ibuprofen with apixaban.
        label = passages[sentence.passage - 1].ingredient
        target = alert.other if label == alert.proposed else alert.proposed
        if not names_any(quote, GROUP_WORDS.get(target, (target,))):
            return f"the quote does not speak about {target}"
    # Medicines of the alert, and those the rule text names (such as the paracetamol it
    # recommends instead), may be mentioned; others named in a label passage may not.
    rule = _plain(alert.rule_text)
    allowed = {alert.proposed, alert.other} | {
        ingredient
        for ingredient in set(names.values())
        if ingredient in rule or US_NAMES.get(ingredient, "~") in rule
    }
    for name, ingredient in names.items():
        if ingredient not in allowed and occurs_in(name, sentence.text):
            return f"names another medicine ({name})"
    numbers_known = set(_NUMBER.findall(" ".join(sources)))
    for number in _NUMBER.findall(sentence.text):
        if number not in numbers_known:
            return f"the number {number} is not in the sources"
    if similarity is not None and similarity(sentence.text, sentence.quote) < MIN_SIMILARITY:
        return "the sentence does not say what the quote says"
    return None


def explain(
    alert: AlertFacts,
    passages: list[Passage],
    chat: Chat,
    *,
    model: str = "",
    names: dict[str, str] | None = None,
    similarity: Similarity | None = None,
    retries: int = 1,
) -> Explanation:
    """Explain one alert from its evidence; the rule text whenever that is not possible.

    Only interactions are explained: the evaluation covered them alone, and the checks of
    sections and quotes are built for a pair of medicines. Allergy, contraindication,
    duplication and dose alerts show the rule text.
    """
    if alert.kind != "interaction":
        return fallback(alert, "Explanations are generated for interactions only", model=model)
    started = time.perf_counter()
    usable = evidence(alert, passages)
    if not usable:
        return fallback(alert, "No label passage supports this alert", model=model)
    prompt = build_prompt(alert, usable)
    sentences = None
    for _ in range(1 + retries):
        try:
            answer = chat(SYSTEM, prompt, SCHEMA)
        except ModelUnavailable as error:
            return fallback(alert, str(error), model=model, unavailable=True)
        sentences = parse(answer)
        if sentences is not None:
            break
    seconds = time.perf_counter() - started
    if sentences is None:
        return fallback(
            alert,
            "The model answer did not match the schema",
            model=model,
            seconds=seconds,
            evidence=usable,
        )

    for sentence in sentences:
        sentence.problem = problem_of(sentence, alert, usable, names or {}, similarity)
    kept = [s for s in sentences if s.problem is None]
    if not any(s.passage >= 1 for s in kept):
        return fallback(
            alert,
            "No sentence of the model is supported by a label passage",
            sentences=sentences,
            model=model,
            seconds=seconds,
            evidence=usable,
        )
    cited = [usable[n - 1] for n in sorted({s.passage for s in kept if s.passage >= 1})]
    return Explanation(
        text=" ".join(_end(s.text) for s in kept),
        mode="generated",
        cited=cited,
        sentences=sentences,
        model=model,
        seconds=seconds,
        evidence=usable,
    )


def _end(text: str) -> str:
    return text if text.endswith((".", "!", "?")) else text + "."


# ------------------------------------------------------------- embeddings

Embed = Callable[[list[str]], list[list[float]]]


# Hosts that keep the alert text on this machine (NFR-08): loopback, and the Mac host as
# seen from a Docker container. The extraction call gets the same check in MED-34.
LOCAL_MODEL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "host.docker.internal"})


def ollama_embed(url: str, model: str, timeout: float = 60.0) -> Embed:
    """Embeddings from the local model server, only on a local host and never through a
    proxy: trust_env=False ignores HTTP_PROXY, which would apply even to 127.0.0.1."""

    def embed(texts: list[str]) -> list[list[float]]:
        host = (urlsplit(url).hostname or "").lower()
        if host not in LOCAL_MODEL_HOSTS:
            raise ModelUnavailable(f"The embedding model host {host!r} is not local (NFR-08)")
        body = {"model": model, "input": texts, "keep_alive": "30m"}
        try:
            with httpx.Client(timeout=timeout, trust_env=False) as client:
                response = client.post(f"{url.rstrip('/')}/api/embed", json=body)
        except httpx.HTTPError as error:
            raise ModelUnavailable(f"The embedding model is not reachable: {error}") from error
        if response.status_code != 200:
            raise ModelUnavailable(f"The embedding model answered {response.status_code}")
        try:
            vectors = response.json().get("embeddings")
        except (ValueError, AttributeError) as error:
            raise ModelUnavailable("The embedding model gave an unusable answer") from error
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ModelUnavailable("The embedding model gave an unusable answer")
        return vectors

    return embed


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = (sum(x * x for x in a) ** 0.5) * (sum(y * y for y in b) ** 0.5)
    return dot / norm if norm else 0.0


def similarity_from(embed: Embed) -> Similarity:
    def similarity(a: str, b: str) -> float:
        first, second = embed([a, b])
        return cosine(first, second)

    return similarity


def query_text(alert: AlertFacts) -> str:
    """What the passages are searched with."""
    return f"{alert.proposed} {alert.conflicting}: {alert.mechanism}"
