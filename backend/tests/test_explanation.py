"""MED-33: explanations of alerts from label passages, with fake models."""

import json
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import explanation as xp
from app.extraction import ModelUnavailable

REPOSITORY = Path(__file__).resolve().parents[2]

WARFARIN_IBUPROFEN = xp.AlertFacts(
    kind="interaction",
    level="critical",
    proposed="ibuprofen",
    conflicting="warfarin",
    other="warfarin",
    mechanism="An NSAID damages the stomach lining and impairs platelets, so bleeding risk "
    "rises sharply.",
    recommendation="Replace the NSAID, for example with paracetamol; if unavoidable, add "
    "stomach protection and monitor.",
)

LABEL = xp.Passage(
    id=7,
    ingredient="warfarin",
    section="drug_interactions",
    text="Coadministration of warfarin with NSAIDs such as ibuprofen increases the risk of "
    "serious bleeding. Monitor INR closely. Bleeding risk is 2 to 3 times higher.",
    distance=0.30,
)

NAMES = {
    "warfarin": "warfarin",
    "варфарин": "warfarin",
    "ibuprofen": "ibuprofen",
    "ибупрофен": "ibuprofen",
    "нурофен": "ibuprofen",
    "paracetamol": "paracetamol",
    "парацетамол": "paracetamol",
    "omeprazole": "omeprazole",
    "омепразол": "omeprazole",
}

QUOTE = "warfarin with NSAIDs such as ibuprofen increases the risk of serious bleeding"


def sentence(text, passage=1, quote=QUOTE):
    return {"text": text, "passage": passage, "quote": quote}


def answering(*answers):
    calls = []

    def chat(system, prompt, schema):
        calls.append(prompt)
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)

    chat.calls = calls
    return chat


def explain(chat, passages=(LABEL,), similarity=None, alert=WARFARIN_IBUPROFEN):
    return xp.explain(alert, list(passages), chat, model="fake", names=NAMES, similarity=similarity)


def test_a_supported_answer_is_shown_and_cites_its_passage():
    chat = answering(
        {
            "sentences": [
                sentence("Ибупрофен вместе с варфарином повышает риск серьёзного кровотечения"),
                sentence(
                    "Лучше заменить НПВС на парацетамол.",
                    passage=0,
                    quote="Replace the NSAID, for example with paracetamol",
                ),
            ]
        }
    )

    result = explain(chat)

    assert result.mode == "generated" and result.reason is None
    assert result.text == (
        "Ибупрофен вместе с варфарином повышает риск серьёзного кровотечения. "
        "Лучше заменить НПВС на парацетамол."
    )
    assert result.cited == [LABEL]
    assert "Фрагмент 1 (инструкция warfarin" in chat.calls[0]
    assert "Фрагмент 0 (текст правила)" in chat.calls[0]


@pytest.mark.parametrize(
    ("bad", "problem"),
    [
        (sentence("Риск кровотечения высок.", quote="raises the risk of fatal bleeding"), "quote"),
        (sentence("Риск кровотечения повышается.", quote="Monitor INR closely."), "quote"),
        (sentence("Омепразол снижает риск кровотечения."), "another medicine"),
        (sentence("Риск кровотечения выше в 5 раз."), "number 5"),
        (sentence("Сочетание безопасно при контроле МНО."), "safe"),
        (sentence("Риск кровотечения повышается.", passage=4), "not given"),
        (sentence("Риск кровотечения повышается.", quote="risk"), "quote"),
    ],
)
def test_an_unsupported_sentence_is_dropped(bad, problem):
    good = sentence("Сочетание с варфарином повышает риск серьёзного кровотечения.")

    result = explain(answering({"sentences": [good, bad]}))

    assert result.mode == "generated"
    assert result.text == good["text"]
    assert problem in result.sentences[1].problem
    assert result.sentences[0].problem is None


def test_numbers_from_the_passage_are_allowed():
    text = "Риск кровотечения выше в 2 to 3 раза."
    result = explain(
        answering(
            {
                "sentences": [
                    sentence(
                        text,
                        quote="ibuprofen increases the risk of serious bleeding. Monitor INR "
                        "closely. Bleeding risk is 2 to 3 times higher",
                    )
                ]
            }
        )
    )

    assert result.mode == "generated"


def test_a_sentence_far_from_its_quote_is_dropped():
    result = explain(
        answering({"sentences": [sentence("Пациенту нужно больше гулять.")]}),
        similarity=lambda a, b: 0.1,
    )

    assert result.mode == "fallback"
    assert "does not say what the quote says" in result.sentences[0].problem


def test_the_alert_itself_is_never_part_of_what_the_model_returns():
    """NFR-03: the model output has no level or alert fields, and the facts are frozen."""
    assert set(xp.SCHEMA["properties"]) == {"sentences"}
    with pytest.raises(AttributeError):
        WARFARIN_IBUPROFEN.level = "informational"


# ---------------------------------------------------------------- no evidence: fallback

FAR = xp.Passage(text=LABEL.text, ingredient="warfarin", distance=0.9)
OFF_TOPIC = xp.Passage(
    text="Warfarin may cause skin necrosis. Discontinue if necrosis occurs.",
    ingredient="warfarin",
    distance=0.2,
)
ONLY_RULE = {
    "sentences": [
        sentence("Повышается риск кровотечения.", passage=0, quote="so bleeding risk rises sharply")
    ]
}


@pytest.mark.parametrize(
    ("passages", "chat", "reason"),
    [
        ([], answering(ONLY_RULE), "No label passage"),
        ([FAR], answering(ONLY_RULE), "No label passage"),
        ([OFF_TOPIC], answering(ONLY_RULE), "No label passage"),
        ([LABEL], answering(ModelUnavailable("down")), "down"),
        ([LABEL], answering("not json", {"sentences": []}), "did not match"),
        ([LABEL], answering(ONLY_RULE), "No sentence of the model is supported"),
        (
            [LABEL],
            answering({"sentences": [sentence("Всё хорошо.", quote="nothing like this")]}),
            "No sentence of the model is supported",
        ),
    ],
    ids=[
        "no passages",
        "passage too far",
        "passage does not name the other medicine",
        "model down",
        "invalid answer twice",
        "only the rule text cited",
        "nothing supported",
    ],
)
def test_without_evidence_the_rule_text_is_shown(passages, chat, reason):
    result = explain(chat, passages)

    assert result.mode == "fallback"
    assert result.text == WARFARIN_IBUPROFEN.rule_text
    assert reason in result.reason
    assert result.cited == []


def test_without_passages_the_model_is_not_even_asked():
    chat = answering(ONLY_RULE)

    explain(chat, [])

    assert chat.calls == []


def test_an_invalid_answer_is_retried_once():
    chat = answering("{", {"sentences": [sentence("Риск серьёзного кровотечения растёт.")]})

    result = explain(chat)

    assert result.mode == "generated" and len(chat.calls) == 2


def test_passages_of_either_label_count_when_they_name_the_other_medicine():
    of_ibuprofen = xp.Passage(
        text="NSAIDs may enhance the effect of anticoagulants such as warfarin.",
        ingredient="ibuprofen",
        distance=0.3,
    )
    of_ibuprofen_unrelated = xp.Passage(
        text="Ibuprofen may cause stomach bleeding in older adults.",
        ingredient="ibuprofen",
        distance=0.3,
    )

    kept = xp.evidence(WARFARIN_IBUPROFEN, [of_ibuprofen, of_ibuprofen_unrelated, LABEL])

    assert kept == [of_ibuprofen, LABEL]


def test_cosine():
    assert xp.cosine([1, 0], [1, 0]) == 1
    assert xp.cosine([1, 0], [0, 1]) == 0


# ---------------------------------------------------------------- through the API

VECTOR = [1.0] + [0.0] * 1023


class FakeModels:
    def __init__(self, answer):
        self.answer = answer
        self.chats = 0

    def models(self):
        from app.api.explanations import Models

        def chat(system, prompt, schema):
            self.chats += 1
            return json.dumps(self.answer, ensure_ascii=False)

        return Models(chat=chat, embed=lambda texts: [VECTOR for _ in texts], name="fake")


def with_models(world, fake):
    from app.api.explanations import get_models

    world.client.app.dependency_overrides[get_models] = fake.models


def generation(monkeypatch, on):
    from app.config import get_settings

    monkeypatch.setenv("GENERATED_EXPLANATIONS", "true" if on else "false")
    get_settings.cache_clear()


@pytest.fixture
def generation_on(world, monkeypatch):
    generation(monkeypatch, True)


def add_label(world, ingredient, text):
    from app.models import LabelChunk

    with world.session() as session:
        chunk = LabelChunk(
            drug_id=world.drug_ids[ingredient],
            section="drug_interactions",
            content=text,
            source="openFDA drug label",
            source_version="set-1 v1",
            source_date=date(2026, 1, 1),
            source_url="https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid=set-1",
            embedding=VECTOR,
        )
        session.add(chunk)
        session.commit()
        return chunk.id


def critical_alert(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    created = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()
    alert = next(a for a in created["alerts"] if a["level"] == "critical")
    return created, alert


def test_the_api_stores_a_checked_explanation_once(world, generation_on):
    from app.models import Alert, AlertExplanation, AuditEvent

    chunk_id = add_label(world, "warfarin", LABEL.text)
    created, alert = critical_alert(world)
    fake = FakeModels({"sentences": [sentence("Риск серьёзного кровотечения возрастает.")]})
    with_models(world, fake)
    doctor = world.headers("doctor_a")
    with world.session() as session:
        before = [
            (a.id, a.severity, a.rule_code, a.mechanism, a.recommendation)
            for a in session.scalars(select(Alert).order_by(Alert.id))
        ]

    first = world.client.post(f"/alerts/{alert['id']}/explanation", headers=doctor)
    again = world.client.post(f"/alerts/{alert['id']}/explanation", headers=doctor)

    assert first.status_code == 200, first.text
    body = first.json()
    assert body["mode"] == "generated" and body["stored"] is True
    assert body["text"] == "Риск серьёзного кровотечения возрастает."
    assert [p["id"] for p in body["passages"]] == [chunk_id]
    assert body["passages"][0]["url"].startswith("https://dailymed")
    assert again.json() == body and fake.chats == 1
    shown = world.client.get(f"/prescriptions/{created['id']}", headers=doctor).json()
    shown_alert = next(a for a in shown["alerts"] if a["id"] == alert["id"])
    assert shown_alert["explanation"] == body["text"]
    assert shown_alert["explanation_mode"] == "generated"
    with world.session() as session:
        after = [
            (a.id, a.severity, a.rule_code, a.mechanism, a.recommendation)
            for a in session.scalars(select(Alert).order_by(Alert.id))
        ]
        stored = session.scalar(select(AlertExplanation))
        events = session.scalar(select(func.count()).where(AuditEvent.action == "explain_alert"))
    assert after == before  # NFR-03: the alert is untouched
    assert stored.sentences[0]["passage_id"] == chunk_id
    assert events == 1


def test_without_a_model_the_rule_text_is_returned_and_not_stored(world, generation_on):
    from app.models import AlertExplanation

    add_label(world, "warfarin", LABEL.text)
    _, alert = critical_alert(world)

    response = world.client.post(
        f"/alerts/{alert['id']}/explanation", headers=world.headers("doctor_a")
    )

    body = response.json()
    assert response.status_code == 200
    assert body["mode"] == "fallback" and body["stored"] is False
    assert body["text"] == f"{alert['mechanism']} {alert['recommendation']}"
    with world.session() as session:
        assert session.scalar(select(func.count()).select_from(AlertExplanation)) == 0


def test_without_label_passages_the_fallback_is_stored(world, generation_on):
    _, alert = critical_alert(world)
    fake = FakeModels({"sentences": [sentence("Риск серьёзного кровотечения возрастает.")]})
    with_models(world, fake)

    body = world.client.post(
        f"/alerts/{alert['id']}/explanation", headers=world.headers("doctor_a")
    ).json()

    assert body["mode"] == "fallback" and body["stored"] is True
    assert "No label passage" in body["reason"] and fake.chats == 0


def test_by_default_only_the_rule_text_is_shown(world):
    """FR-32 is not met yet: unless GENERATED_EXPLANATIONS=true the model is not asked."""
    from app.models import AlertExplanation, AuditEvent

    add_label(world, "warfarin", LABEL.text)
    created, alert = critical_alert(world)
    fake = FakeModels({"sentences": [sentence("Риск серьёзного кровотечения возрастает.")]})
    with_models(world, fake)
    doctor = world.headers("doctor_a")

    response = world.client.post(f"/alerts/{alert['id']}/explanation", headers=doctor)

    body = response.json()
    assert response.status_code == 200, response.text
    assert body["mode"] == "fallback" and body["stored"] is False
    assert body["text"] == f"{alert['mechanism']} {alert['recommendation']}"
    assert "turned off" in body["reason"] and body["passages"] == []
    assert fake.chats == 0
    shown = world.client.get(f"/prescriptions/{created['id']}", headers=doctor).json()
    assert next(a for a in shown["alerts"] if a["id"] == alert["id"])["explanation"] is None
    with world.session() as session:
        assert session.scalar(select(func.count()).select_from(AlertExplanation)) == 0
        events = session.scalar(select(func.count()).where(AuditEvent.action == "explain_alert"))
    assert events == 1


def test_a_stored_explanation_is_hidden_once_generation_is_turned_off(world, monkeypatch):
    add_label(world, "warfarin", LABEL.text)
    created, alert = critical_alert(world)
    fake = FakeModels({"sentences": [sentence("Риск серьёзного кровотечения возрастает.")]})
    with_models(world, fake)
    doctor = world.headers("doctor_a")
    generation(monkeypatch, True)
    generated = world.client.post(f"/alerts/{alert['id']}/explanation", headers=doctor).json()
    assert generated["mode"] == "generated"

    generation(monkeypatch, False)
    body = world.client.post(f"/alerts/{alert['id']}/explanation", headers=doctor).json()
    shown = world.client.get(f"/prescriptions/{created['id']}", headers=doctor).json()

    assert body["mode"] == "fallback" and body["text"] != generated["text"]
    shown_alert = next(a for a in shown["alerts"] if a["id"] == alert["id"])
    assert shown_alert["explanation"] is None and shown_alert["explanation_mode"] is None
    assert fake.chats == 1


def test_the_alerts_are_the_same_with_and_without_the_model(world):
    """NFR-03: the safety check never depends on the language model."""
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    without = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()
    with_models(world, FakeModels({"sentences": []}))
    with_ = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()

    def alert_set(prescription):
        return sorted(
            (a["rule_code"], a["level"], a["conflicting"]) for a in prescription["alerts"]
        )

    assert alert_set(without) == alert_set(with_)
    assert without["summary"] == with_["summary"]


def test_another_clinic_cannot_ask_for_an_explanation(world):
    _, alert = critical_alert(world)

    response = world.client.post(
        f"/alerts/{alert['id']}/explanation", headers=world.headers("doctor_b")
    )

    assert response.status_code == 403


def test_an_interaction_is_explained_only_from_interaction_sections():
    """A warning can name the other drug only to compare with it (azithromycin label)."""
    comparison = xp.Passage(
        text="Studies showed a higher risk of cardiovascular death with azithromycin than "
        "with amoxicillin.",
        ingredient="azithromycin",
        section="warnings_and_cautions",
        distance=0.2,
    )
    alert = xp.AlertFacts(
        kind="interaction",
        level="informational",
        proposed="amoxicillin",
        conflicting="azithromycin",
        other="azithromycin",
        mechanism="Minor interaction.",
        recommendation="Be aware of the combination.",
    )

    assert xp.evidence(alert, [comparison]) == []


def test_at_most_three_passages_are_given_to_the_model():
    many = [xp.Passage(text=LABEL.text, ingredient="warfarin", distance=0.1 * n) for n in range(5)]

    assert len(xp.evidence(WARFARIN_IBUPROFEN, many)) == xp.PASSAGES


def test_a_quote_must_speak_about_the_other_medicine():
    """An ibuprofen passage about warfarin does not explain ibuprofen with apixaban."""
    alert = xp.AlertFacts(
        kind="interaction",
        level="review",
        proposed="apixaban",
        conflicting="ibuprofen",
        other="ibuprofen",
        mechanism="An NSAID added to an anticoagulant raises the risk of bleeding.",
        recommendation="Use paracetamol if possible.",
    )
    of_ibuprofen = xp.Passage(
        text="The effects of warfarin and NSAIDs on GI bleeding are synergistic. Ibuprofen "
        "may increase bleeding in patients on anticoagulants.",
        ingredient="ibuprofen",
        section="drug_interactions",
        distance=0.2,
    )
    answer = {
        "sentences": [
            sentence("Риск ЖКК выше.", quote="The effects of warfarin and NSAIDs on GI bleeding"),
            sentence(
                "Ибупрофен может усилить кровотечение.",
                quote="may increase bleeding in patients on anticoagulants",
            ),
        ]
    }

    result = xp.explain(alert, [of_ibuprofen], answering(answer), names=NAMES)

    assert "does not speak about apixaban" in result.sentences[0].problem
    assert result.sentences[1].problem is None
    assert result.text == "Ибупрофен может усилить кровотечение."


def test_medicines_named_only_in_a_label_passage_may_not_be_mentioned():
    passage = xp.Passage(
        text="Coadministration of warfarin with NSAIDs such as ibuprofen or with omeprazole "
        "increases the risk of serious bleeding.",
        ingredient="warfarin",
        section="drug_interactions",
        distance=0.2,
    )
    answer = {
        "sentences": [
            sentence(
                "Омепразол тоже повышает риск.",
                quote="NSAIDs such as ibuprofen or with omeprazole",
            )
        ]
    }

    result = explain(answering(answer), [passage])

    assert "another medicine" in result.sentences[0].problem


def test_a_rule_that_only_rates_the_pair_is_not_offered_as_a_source():
    rated = xp.AlertFacts(
        kind="interaction",
        level="review",
        proposed="ibuprofen",
        conflicting="warfarin",
        other="warfarin",
        mechanism="DDInter 2.0 rates this combination as a moderate interaction.",
        recommendation="Use with caution.",
        generic_rule=True,
    )
    chat = answering(
        {
            "sentences": [
                sentence("Возможна гиперкалиемия.", passage=0, quote="rates this combination as"),
                sentence("Риск серьёзного кровотечения растёт."),
            ]
        }
    )

    result = xp.explain(rated, [LABEL], chat, names=NAMES)

    assert "Фрагмент 0" not in chat.calls[0]
    assert "general rating" in result.sentences[0].problem
    assert result.text == "Риск серьёзного кровотечения растёт."


OMEPRAZOLE_CLARITHROMYCIN = xp.AlertFacts(
    kind="interaction",
    level="review",
    proposed="clarithromycin",
    conflicting="omeprazole",
    other="omeprazole",
    mechanism="DDInter 2.0 rates this combination as a moderate interaction.",
    recommendation="Use with caution.",
    generic_rule=True,
)
CLARITHROMYCIN_LABEL = xp.Passage(
    text="Refer to the Contraindications section of the prescribing information for "
    "clarithromycin and amoxicillin, when administered in combination with omeprazole. "
    "Omeprazole may increase clarithromycin plasma concentrations.",
    ingredient="clarithromycin",
    section="contraindications",
    distance=0.3,
)


def test_a_pointer_to_contraindications_does_not_support_avoiding_the_pair():
    """Evaluation run 3, alert 98: both sentences passed the quote and similarity checks."""
    pointer = "Refer to the Contraindications section of the prescribing information for "
    names = {**NAMES, "кларитромицин": "clarithromycin", "clarithromycin": "clarithromycin"}
    answer = {
        "sentences": [
            sentence(
                "Сочетание омепразола и кларитромицина опасно, так как инструкция прямо "
                "указывает на необходимость избегать их одновременного применения.",
                quote=pointer + "clarithromycin and amoxicillin, when administered in "
                "combination with omeprazole",
            ),
            sentence(
                "Врачу следует избегать назначения омепразола вместе с кларитромицином "
                "согласно разделу противопоказаний.",
                quote=pointer + "clarithromycin and amoxicillin",
            ),
            sentence(
                "Омепразол может повышать концентрацию кларитромицина в плазме.",
                quote="Omeprazole may increase clarithromycin plasma concentrations.",
            ),
        ]
    }

    result = xp.explain(
        OMEPRAZOLE_CLARITHROMYCIN, [CLARITHROMYCIN_LABEL], answering(answer), names=names
    )

    assert "tells to avoid" in result.sentences[0].problem
    assert "tells to avoid" in result.sentences[1].problem
    assert result.sentences[2].problem is None
    assert result.text == "Омепразол может повышать концентрацию кларитромицина в плазме."


@pytest.mark.parametrize(
    "quote",
    [
        "Avoid concurrent use of warfarin with NSAIDs such as ibuprofen",
        "warfarin with NSAIDs such as ibuprofen is contraindicated",
        "warfarin should not be given with NSAIDs such as ibuprofen",
    ],
)
def test_avoiding_the_pair_is_allowed_when_the_quote_says_so(quote):
    passage = xp.Passage(
        text=f"{quote}. Monitor INR.", ingredient="warfarin", section="drug_interactions"
    )
    text = "Следует избегать одновременного применения варфарина и ибупрофена."

    result = explain(answering({"sentences": [sentence(text, quote=quote)]}), [passage])

    assert result.sentences[0].problem is None
    assert result.text == text


@pytest.mark.parametrize(
    "text",
    [
        "Следует отменить кларитромицин при приёме омепразола.",
        "Прекратите приём омепразола на время лечения кларитромицином.",
        "Омепразол не принимают вместе с кларитромицином.",
    ],
)
def test_other_instructions_to_stop_need_a_quote_that_says_so(text):
    """Review of #32: the alert-98 check missed these wordings."""
    pointer = (
        "Refer to the Contraindications section of the prescribing information for "
        "clarithromycin and amoxicillin, when administered in combination with omeprazole"
    )
    names = {**NAMES, "кларитромицин": "clarithromycin", "clarithromycin": "clarithromycin"}
    result = xp.explain(
        OMEPRAZOLE_CLARITHROMYCIN,
        [CLARITHROMYCIN_LABEL],
        answering({"sentences": [sentence(text, quote=pointer)]}),
        names=names,
    )

    assert "tells to avoid" in result.sentences[0].problem
    assert result.mode == "fallback"


@pytest.mark.parametrize(
    "text",
    [
        "Клинически значимого взаимодействия нет.",
        "Взаимодействие варфарина и ибупрофена незначимо.",
        "Варфарин не взаимодействует с ибупрофеном.",
        "Нет клинически значимого влияния на варфарин.",
    ],
)
def test_a_sentence_denying_the_interaction_is_dropped(text):
    result = explain(answering({"sentences": [sentence(text)]}))

    assert result.sentences[0].problem == "says the combination is safe"
    assert result.mode == "fallback"


@pytest.mark.parametrize("kind", ["allergy", "contraindication", "dose", "duplication"])
def test_only_interactions_are_explained(kind):
    alert = xp.AlertFacts(
        kind=kind,
        level="critical",
        proposed="amoxicillin",
        conflicting="penicillin",
        other=None,
        mechanism="The patient is allergic to penicillins.",
        recommendation="Do not prescribe amoxicillin.",
    )
    chat = answering({"sentences": [sentence("Аллергия на пенициллины.")]})

    result = xp.explain(alert, [LABEL], chat, names=NAMES)

    assert result.mode == "fallback" and result.text == alert.rule_text
    assert chat.calls == []  # the model is not asked


@pytest.mark.parametrize(
    ("text", "words", "expected"),
    [
        ("Carbamazepine induces CYP3A4.", ("arb",), False),
        ("ARBs and NSAIDs reduce renal function.", ("arb",), True),
        ("Nystatin oral suspension.", ("statin",), False),
        ("Statins may increase INR.", ("statin",), True),
        ("other anticoagulants", ("anticoagulant",), True),
        ("Use with a proton pump inhibitor (PPI).", ("ppi",), True),
        ("Clopidogrel is a prodrug.", ("ppi",), False),
    ],
)
def test_group_words_are_matched_as_whole_words(text, words, expected):
    assert xp.names_any(text, words) is expected


def test_the_api_filter_knows_the_russian_names_of_the_evaluation(monkeypatch):
    monkeypatch.syspath_prepend(str(REPOSITORY))
    from ai.eval.notes import RU_GENERIC

    assert xp.RUSSIAN_NAMES == RU_GENERIC


def test_the_api_drops_a_sentence_naming_another_medicine_in_russian(world):
    from app.api import explanations as api

    with world.session() as session:
        names = api.medicine_names(session)

    assert names["кларитромицин"] == "clarithromycin" and names["омепразол"] == "omeprazole"


def test_embeddings_ignore_proxy_settings_and_stay_local(monkeypatch):
    import httpx

    made = []
    real = httpx.Client

    def client(**kwargs):
        made.append(kwargs)
        return real(
            **kwargs,
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, json={"embeddings": [[0.1], [0.2]]})
            ),
        )

    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:3128")
    monkeypatch.setattr(xp.httpx, "Client", client)

    assert xp.ollama_embed("http://127.0.0.1:11434", "bge-m3")(["a", "b"]) == [[0.1], [0.2]]
    assert made[0]["trust_env"] is False
    with pytest.raises(ModelUnavailable, match="not local"):
        xp.ollama_embed("https://embed.example.com", "bge-m3")(["a"])


def test_the_evaluation_never_overwrites_the_review_sheet(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPOSITORY))
    from ai.eval.explanations import write_review

    sheet = tmp_path / "explanations-review.md"
    sheet.write_text("| team marks |", encoding="utf-8")

    written = write_review(tmp_path / "explanations", "new sheet")

    assert sheet.read_text(encoding="utf-8") == "| team marks |"
    assert written.name == "explanations-review-new.md"
    assert written.read_text(encoding="utf-8") == "new sheet"
