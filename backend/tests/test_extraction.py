"""MED-34: entity suggestions from the visit note, with a fake language model."""

import json

import httpx
import pytest
from sqlalchemy import select

from app import extraction as ex


def entity(kind, text, dose=None, frequency=None, negated=False):
    return {"kind": kind, "text": text, "dose": dose, "frequency": frequency, "negated": negated}


def answering(*answers):
    """A fake model that gives the answers in turn and records the prompts."""
    calls = []

    def chat(system, prompt, schema):
        calls.append((system, prompt, schema))
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)

    chat.calls = calls
    return chat


NOTE = (
    "АГ 2 ст. Принимает Лизиноприл 10 мг утром, сам пьёт нурофен при болях. "
    "Аллергия на пенициллины (крапивница). Аллергии на другие препараты отрицает. АД 150/95."
)


def test_valid_entities_become_suggestions_and_negations_are_kept_apart():
    chat = answering(
        {
            "entities": [
                entity("condition", "АГ 2 ст"),
                entity("medication", "Лизиноприл", "10 мг", "утром"),
                entity("medication", "нурофен", None, "при болях"),
                entity("allergy", "пенициллины"),
                entity("allergy", "Аллергии на другие препараты", negated=True),
                entity("observation", "АД 150/95"),
            ]
        }
    )

    result = ex.extract(NOTE, chat, model="fake")

    assert [e.text for e in result.entities] == [
        "АГ 2 ст",
        "Лизиноприл",
        "нурофен",
        "пенициллины",
        "АД 150/95",
    ]
    assert [e.text for e in result.negated] == ["Аллергии на другие препараты"]
    assert result.error is None and result.attempts == 1
    system, prompt, schema = chat.calls[0]
    assert schema == ex.SCHEMA and NOTE in prompt and "Примеры" in prompt


def test_an_entity_that_is_not_in_the_note_is_dropped():
    chat = answering(
        {"entities": [entity("medication", "варфарин", "5 мг"), entity("medication", "нурофена")]}
    )

    result = ex.extract(NOTE, chat)

    assert [e.text for e in result.dropped] == ["варфарин"]  # never written by the doctor
    assert [e.text for e in result.entities] == ["нурофена"]  # another ending is fine


def test_an_invalid_answer_is_retried_once_then_given_up():
    good = {"entities": [entity("observation", "АД 150/95")]}

    retried = ex.extract(NOTE, answering("not json", good))
    failed = ex.extract(NOTE, answering({"entities": [{"kind": "drug"}]}, "{}"))

    assert retried.attempts == 2 and retried.error is None and len(retried.entities) == 1
    assert failed.attempts == 2 and failed.entities == []
    assert failed.error == "The model answer did not match the schema"


def test_an_unreachable_model_gives_no_suggestions_and_a_reason():
    result = ex.extract(NOTE, answering(ex.ModelUnavailable("down")))

    assert result.entities == [] and result.error == "down" and result.attempts == 1


@pytest.mark.parametrize(
    "answer",
    [
        [],
        {"entities": {}},
        {"entities": [entity("medication", " ")]},
        {"entities": [entity("medication", "a", dose=5)]},
        {"entities": [entity("medication", "a") | {"extra": 1}]},
        {"entities": [entity("medication", "a", negated="no")]},
    ],
)
def test_the_validation_is_strict(answer):
    assert ex.validate(answer) is None


def test_duplicates_are_suggested_once():
    chat = answering(
        {"entities": [entity("medication", "Нурофен"), entity("medication", "нурофен")]}
    )

    assert len(ex.extract(NOTE, chat).entities) == 1


@pytest.mark.parametrize(
    ("text", "note", "expected"),
    [
        ("ибупрофен", "от ибупрофена отказалась", True),
        ("Хронический гастрит", "хр. гастрит, хронический гастрит в ремиссии", True),
        ("варфарин", "пьёт аспирин", False),
        ("АД", "АД 150/95", True),
        ("", "АД", False),
    ],
)
def test_occurs_in(text, note, expected):
    assert ex.occurs_in(text, note) is expected


NAMES = {"нурофен": 1, "ибупрофен": 1, "лизиноприл": 2, "диротон": 2, "нурофен форте": 3}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Нурофена", 1),
        ("нурофен форте 400", 3),  # the longest name wins
        ("Диротон 10 мг", 2),
        ("но-шпа", None),
    ],
)
def test_drug_names_are_matched(text, expected):
    assert ex.match_drug(text, NAMES) == expected


def test_allergy_groups_are_matched():
    assert ex.match_group("на пенициллины") == "penicillin"
    assert ex.match_group("непереносимость НПВС") == "nsaid"
    assert ex.match_group("пыльца") is None


@pytest.mark.parametrize(
    "text", ["нистатин", "аллергия на нистатин", "пеницилламин", "на Пеницилламин сыпь"]
)
def test_a_group_word_inside_another_name_is_not_a_group(text):
    assert ex.match_group(text) is None


def test_a_group_word_must_start_a_word():
    assert ex.match_group("аллергия на статины") == "statin"
    assert ex.match_group("пенициллиновый ряд") == "penicillin"


# ------------------------------------------------------------------- the model call


def recording_client(monkeypatch, answer: httpx.Response):
    """Replace httpx.Client in app.extraction; record its settings and the requests."""
    made, sent = [], []
    real = httpx.Client

    def client(**kwargs):
        made.append(kwargs)

        def handle(request):
            sent.append(request)
            return answer

        return real(**kwargs, transport=httpx.MockTransport(handle))

    monkeypatch.setattr(ex.httpx, "Client", client)
    return made, sent


def test_the_model_call_ignores_proxy_settings(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)
    answer = httpx.Response(200, json={"message": {"content": '{"entities": []}'}})
    made, sent = recording_client(monkeypatch, answer)

    text = ex.ollama_chat("http://127.0.0.1:11434", "m")("system", "заметка", {})

    assert text == '{"entities": []}'
    assert made and all(kwargs["trust_env"] is False for kwargs in made)
    assert sent[0].url.host == "127.0.0.1"


@pytest.mark.parametrize("url", ["http://10.0.0.5:11434", "https://llm.example.com"])
def test_a_model_url_outside_this_machine_is_refused(monkeypatch, url):
    made, sent = recording_client(monkeypatch, httpx.Response(200, json={}))

    with pytest.raises(ex.ModelUnavailable, match="not local"):
        ex.ollama_chat(url, "m")("system", "заметка", {})
    assert sent == []


def test_a_deliberately_added_model_host_is_used(monkeypatch):
    answer = httpx.Response(200, json={"message": {"content": "x"}})
    made, sent = recording_client(monkeypatch, answer)

    assert ex.ollama_chat("http://ollama:11434", "m", extra_hosts="ollama")("s", "p", {}) == "x"


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(200, text="<html>proxy</html>"),
        httpx.Response(200, json={"error": "model not found"}),
        httpx.Response(503, text="busy"),
    ],
)
def test_an_unusable_model_answer_is_model_unavailable(monkeypatch, answer):
    recording_client(monkeypatch, answer)

    with pytest.raises(ex.ModelUnavailable):
        ex.ollama_chat("http://127.0.0.1:11434", "m")("system", "заметка", {})


# ----------------------------------------------------------------- through the API


@pytest.fixture
def visit(world):
    from app import models as m

    with world.session() as session:
        for name, ingredient in [("Нурофен", "ibuprofen"), ("Диротон", "lisinopril")]:
            session.add(m.DrugName(drug_id=world.drug_ids[ingredient], name=name, is_brand=True))
        session.commit()
    response = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        headers=world.headers("doctor_a"),
        json={"note": NOTE},
    )
    return response.json()


def use_model(world, chat):
    from app.api.extraction import get_chat

    world.client.app.dependency_overrides[get_chat] = lambda: chat


def extract(world, visit_id, who="doctor_a"):
    return world.client.post(f"/visits/{visit_id}/extract", headers=world.headers(who))


def test_suggestions_are_mapped_to_drugs_classes_and_codes(world, visit):
    use_model(
        world,
        answering(
            {
                "entities": [
                    entity("condition", "АГ 2 ст"),
                    entity("medication", "Лизиноприл", "10 мг", "утром"),
                    entity("medication", "нурофен", None, "при болях"),
                    entity("allergy", "пенициллины"),
                    entity("allergy", "Аллергии на другие препараты", negated=True),
                    entity("medication", "варфарин"),
                ]
            }
        ),
    )

    body = extract(world, visit["id"]).json()

    assert body["available"] and body["error"] is None and body["visit_version"] == 1
    found = {s["text"]: s for s in body["suggestions"]}
    assert set(found) == {"АГ 2 ст", "Лизиноприл", "нурофен", "пенициллины"}
    assert found["нурофен"]["drug_id"] == world.drug_ids["ibuprofen"]
    # The Russian generic name is not in the name table yet (MED-31): shown as unmapped.
    assert found["Лизиноприл"]["drug_id"] is None and found["Лизиноприл"]["mapped"] is False
    assert (
        found["Лизиноприл"]["dose"] == "10 мг" and found["Лизиноприл"]["entry_kind"] == "medication"
    )
    assert found["АГ 2 ст"]["code"] == "I10"  # an abbreviation, matched as a whole word
    # A group allergy points to a drug of the class, so the engine checks the whole class.
    assert found["пенициллины"]["drug_id"] == world.drug_ids["amoxicillin"]
    assert body["negated"] == ["Аллергии на другие препараты"]
    assert all(s["decision"] == "pending" for s in body["suggestions"])


def test_answers_to_suggestions_are_kept_for_the_evaluation(world, visit):
    from app import models as m

    use_model(
        world,
        answering(
            {
                "entities": [
                    entity("medication", "нурофен", None, "при болях"),
                    entity("medication", "Лизиноприл", "10 мг", "утром"),
                    entity("observation", "АД 150/95"),
                ]
            }
        ),
    )
    suggestions = {s["text"]: s for s in extract(world, visit["id"]).json()["suggestions"]}
    url = f"/visits/{visit['id']}/entities"
    headers = world.headers("doctor_a")
    nurofen, lisinopril, pressure = (suggestions[k] for k in ("нурофен", "Лизиноприл", "АД 150/95"))

    answer = world.client.post(
        url,
        headers=headers,
        json={
            "entities": [
                {
                    "verdict": "confirm",
                    "kind": "medication",
                    "title": "Нурофен",
                    "drug_id": nurofen["drug_id"],
                    "suggestion_id": nurofen["id"],
                },
                {
                    "verdict": "edit",
                    "kind": "medication",
                    "title": "Лизиноприл",
                    "drug_id": lisinopril["drug_id"],
                    "details": "20 мг утром",
                    "suggestion_id": lisinopril["id"],
                },
                {
                    "verdict": "reject",
                    "kind": "note",
                    "title": "АД 150/95",
                    "suggestion_id": pressure["id"],
                },
            ]
        },
    )

    assert answer.status_code == 201 and len(answer.json()["saved"]) == 2
    with world.session() as session:
        rows = {r.text: r for r in session.scalars(select(m.EntitySuggestion))}
    assert rows["нурофен"].decision == "confirm" and rows["нурофен"].history_entry_id
    # The edited entry is in the history; the original suggestion is still known.
    assert rows["Лизиноприл"].decision == "edit" and rows["Лизиноприл"].dose == "10 мг"
    assert rows["АД 150/95"].decision == "reject" and rows["АД 150/95"].history_entry_id is None

    again = world.client.post(
        url,
        headers=headers,
        json={
            "entities": [
                {"verdict": "confirm", "kind": "note", "title": "x", "suggestion_id": nurofen["id"]}
            ]
        },
    )
    assert again.status_code == 422  # a suggestion is answered once


def test_a_suggestion_of_another_visit_cannot_be_answered(world, visit):
    use_model(world, answering({"entities": [entity("observation", "АД 150/95")]}))
    suggestion = extract(world, visit["id"]).json()["suggestions"][0]
    other = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        headers=world.headers("doctor_a"),
        json={"note": "Повторный приём"},
    ).json()

    response = world.client.post(
        f"/visits/{other['id']}/entities",
        headers=world.headers("doctor_a"),
        json={
            "entities": [
                {
                    "verdict": "confirm",
                    "kind": "note",
                    "title": "АД",
                    "suggestion_id": suggestion["id"],
                }
            ]
        },
    )

    assert response.status_code == 422


def test_a_suggestion_of_an_earlier_note_version_cannot_be_confirmed(world, visit):
    use_model(world, answering({"entities": [entity("medication", "нурофен")]}))
    old = extract(world, visit["id"]).json()["suggestions"][0]
    edited = world.client.post(
        f"/visits/{visit['id']}/versions",
        headers=world.headers("doctor_a"),
        json={"note": "Нурофен отменён. Жалоб нет."},
    )
    assert edited.status_code == 201

    def answer(suggestion):
        return world.client.post(
            f"/visits/{visit['id']}/entities",
            headers=world.headers("doctor_a"),
            json={
                "entities": [
                    {
                        "verdict": "confirm",
                        "kind": "medication",
                        "title": "Ибупрофен",
                        "drug_id": world.drug_ids["ibuprofen"],
                        "suggestion_id": suggestion["id"],
                    }
                ]
            },
        )

    response = answer(old)
    assert response.status_code == 409
    history = world.client.get(
        f"/patients/{world.patient_ids['a']}/history", headers=world.headers("doctor_a")
    ).json()
    assert not any(item["title"] == "Ибупрофен" for item in history)

    # A fresh extraction of the current text can be answered.
    use_model(world, answering({"entities": [entity("observation", "Жалоб нет")]}))
    extraction = extract(world, visit["id"]).json()
    assert extraction["visit_version"] == 2
    fresh = extraction["suggestions"][0]
    response = world.client.post(
        f"/visits/{visit['id']}/entities",
        headers=world.headers("doctor_a"),
        json={
            "entities": [
                {
                    "verdict": "confirm",
                    "kind": "note",
                    "title": "Жалоб нет",
                    "suggestion_id": fresh["id"],
                }
            ]
        },
    )
    assert response.status_code == 201


def test_without_the_model_the_doctor_gets_no_suggestions_and_can_go_on(world, visit):
    from app import models as m

    body = extract(world, visit["id"]).json()  # the default fake is unavailable

    assert body["available"] is False and body["suggestions"] == []
    assert "No language model" in body["error"]
    with world.session() as session:
        event = session.scalars(
            select(m.AuditEvent).where(m.AuditEvent.action == "extract_entities")
        ).one()
    assert (event.success, event.object_type, event.object_id) == (False, "visit", visit["id"])


def test_only_the_author_can_run_the_extraction(world, visit):
    world.add_colleague("doctor_a2")

    assert extract(world, visit["id"], who="doctor_a2").status_code == 403


def test_conditions_get_the_most_specific_icd10_code():
    from app.api.extraction import condition_code

    assert condition_code("Хронический гастрит в ремиссии") == "K29.5"
    assert condition_code("сахарный диабет 2 типа") == "E11.9"
    # Abbreviations are aliases matched as whole words, so "аг" is not found in "диагноз".
    assert condition_code("АГ 2 ст") == "I10"
    assert condition_code("Диагноз уточняется") is None
