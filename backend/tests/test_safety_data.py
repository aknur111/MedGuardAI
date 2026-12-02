from datetime import date

import pytest
from alembic import command
from engine_support import INGREDIENTS, KNOWLEDGE, catalog
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app import models as m
from app.engine.engine import run_checks
from app.engine.types import Level, Proposal, Summary
from app.safety_data import age_in_years, load_knowledge, medicine_of, patient_facts, seed_curated


@pytest.fixture
def session(database_url, alembic_config):
    command.upgrade(alembic_config, "head")
    engine = create_engine(database_url)
    with Session(engine) as session:
        for ingredient, (drug_class, _) in catalog.DRUGS.items():
            session.add(m.Drug(ingredient=ingredient, drug_class=drug_class))
        session.flush()
        yield session
    engine.dispose()


def drug(session, ingredient):
    return session.scalar(select(m.Drug).where(m.Drug.ingredient == ingredient))


def chart(session, *entries):
    patient = m.Patient(full_name="Test Patient", birth_date=date(1990, 6, 15), sex="f")
    session.add(patient)
    session.flush()
    for kind, title, ingredient, code, status in entries:
        session.add(
            m.HistoryEntry(
                patient_id=patient.id,
                kind=kind,
                title=title,
                code=code,
                drug_id=drug(session, ingredient).id if ingredient else None,
                source=m.EntrySource.DOCTOR_CONFIRMED,
                status=status,
            )
        )
    session.flush()
    return patient.id


def test_seeding_loads_every_curated_rule_and_range(session):
    from app.engine import curated

    rules, limits = seed_curated(session)

    assert (rules, limits) == (len(curated.RULES), len(curated.DOSE_LIMITS))
    assert limits == len(INGREDIENTS)


def test_seeding_twice_adds_nothing(session):
    seed_curated(session)

    assert seed_curated(session) == (0, 0)
    assert session.scalar(select(func.count()).select_from(m.DoseLimit)) == len(INGREDIENTS)


def test_the_loaded_knowledge_equals_the_curated_set(session):
    seed_curated(session)

    loaded = load_knowledge(session)

    assert {r.code: r for r in loaded.rules} == {r.code: r for r in KNOWLEDGE.rules}
    assert set(loaded.dose_limits) == set(KNOWLEDGE.dose_limits)


def test_a_rule_that_names_an_unknown_ingredient_fails_loudly(session):
    session.delete(drug(session, "warfarin"))
    session.flush()

    with pytest.raises(KeyError):
        seed_curated(session)


def test_patient_facts_follow_the_chart_and_skip_rejected_entries(session):
    seed_curated(session)
    kinds, active, rejected = m.EntryKind, m.EntryStatus.ACTIVE, m.EntryStatus.REJECTED
    patient_id = chart(
        session,
        (kinds.MEDICATION, "Варфарин", "warfarin", None, active),
        (kinds.MEDICATION, "Нурофен", "ibuprofen", None, rejected),
        (kinds.MEDICATION, "травяной сбор", None, None, active),
        (kinds.ALLERGY, "Пенициллины", "amoxicillin", None, active),
        (kinds.ALLERGY, "пыльца", None, None, active),
        (kinds.CONDITION, "Хронический гастрит", None, "K29.5", active),
        (kinds.PAST_ILLNESS, "Ангина", None, "J03.9", active),
    )

    facts = patient_facts(session, patient_id, today=date(2026, 12, 2))

    assert facts.age_years == 36
    assert [mdc.name for mdc in facts.medicines] == ["warfarin", "травяной сбор"]
    assert facts.medicines[1].is_mapped is False
    assert [(a.label, a.ingredient, a.drug_class) for a in facts.allergies] == [
        ("Пенициллины", "amoxicillin", "penicillin"),
        ("пыльца", None, None),
    ]
    assert [(c.label, c.code) for c in facts.conditions] == [("Хронический гастрит", "K29.5")]


def test_a_check_from_the_database_end_to_end(session):
    seed_curated(session)
    kinds, active = m.EntryKind, m.EntryStatus.ACTIVE
    patient_id = chart(
        session,
        (kinds.MEDICATION, "Варфарин", "warfarin", None, active),
        (kinds.ALLERGY, "Пенициллины", "amoxicillin", None, active),
        (kinds.CONDITION, "Хронический гастрит", None, "K29.5", active),
    )
    knowledge = load_knowledge(session)
    facts = patient_facts(session, patient_id, today=date(2026, 12, 2))

    ibuprofen = Proposal(medicine_of(drug(session, "ibuprofen")), 400, 3)
    amoxicillin = Proposal(medicine_of(drug(session, "amoxicillin")), 500, 3)
    paracetamol = Proposal(medicine_of(drug(session, "paracetamol")), 500, 3)

    first = run_checks(facts, ibuprofen, knowledge)
    second = run_checks(facts, amoxicillin, knowledge)
    third = run_checks(facts, paracetamol, knowledge)

    assert first.summary == Summary.ALERTS and first.findings[0].level == Level.CRITICAL
    assert {f.rule_code for f in first.findings} >= {"IX-001", "CI-001"}
    assert second.findings[0].rule_code == "ALG-SUBSTANCE"
    assert third.summary == Summary.NO_FINDINGS
    assert run_checks(facts, ibuprofen, knowledge) == first


@pytest.mark.parametrize(
    ("born", "today", "expected"),
    [
        (date(1990, 6, 15), date(2026, 6, 14), 35),
        (date(1990, 6, 15), date(2026, 6, 15), 36),
        (date(2000, 2, 29), date(2026, 2, 28), 25),
        (date(2000, 2, 29), date(2026, 3, 1), 26),
    ],
)
def test_the_age_counts_whole_years(born, today, expected):
    assert age_in_years(born, today) == expected
