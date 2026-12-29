"""MED-29: loading DDInter interactions and label passages into the knowledge base."""

import hashlib
import io
from datetime import date

import pytest
from alembic import command
from engine_support import KNOWLEDGE, catalog, medicine
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app import knowledge as kb
from app import models as m
from app.engine.engine import run_checks
from app.engine.types import Condition, Level, Patient, Proposal
from app.safety_data import load_knowledge, medicine_of, seed_curated

# Rows as in the DDInter 2.0 download files (levels as published on 2026-12-05).
DDINTER_CSV = """DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level
DDInter900,Ibuprofen,DDInter1951,Warfarin,Major
DDInter108,Apixaban,DDInter900,Ibuprofen,Major
DDInter1079,Lisinopril,DDInter1095,Losartan,Major
DDInter638,Enalapril,DDInter1707,Spironolactone,Major
DDInter384,Ciprofloxacin,DDInter1164,Metformin,Moderate
DDInter1340,Omeprazole,DDInter1951,Warfarin,Moderate
DDInter83,Amoxicillin,DDInter157,Azithromycin,Minor
DDInter14,Acetaminophen,DDInter83,Amoxicillin,Unknown
DDInter14,Acetaminophen,DDInter1951,Warfarin,Moderate
DDInter1951,Warfarin,DDInter900,Ibuprofen,Major
DDInter1,Abacavir,DDInter1951,Warfarin,Moderate
"""
RELEASED = date(2026, 12, 5)


def pairs(text=DDINTER_CSV):
    return kb.read_ddinter(io.StringIO(text))


def test_rows_are_read_with_our_names_and_stable_codes():
    rows = pairs()

    assert rows[0].drug_a == "ibuprofen" and rows[0].level == "major"
    assert rows[7].drug_a == "paracetamol"  # DDInter says acetaminophen
    assert rows[0].code == rows[9].code == "DDI-900-1951"  # the same pair in both orders


def test_only_rated_pairs_of_known_substances_are_selected():
    known = set(catalog.DRUGS)

    selected = kb.select_pairs(pairs(), known)

    assert frozenset({"paracetamol", "amoxicillin"}) not in selected  # Unknown level
    assert all(pair.ingredients <= known for pair in selected.values())  # no abacavir
    assert len(selected) == 8  # the warfarin-ibuprofen pair counts once
    with_unknown = kb.select_pairs(pairs(), known, include_unknown=True)
    assert frozenset({"paracetamol", "amoxicillin"}) in with_unknown


def test_chunks_follow_sentences_and_keep_all_text():
    text = " ".join(f"Sentence number {n} says something about bleeding." for n in range(60))

    parts = kb.chunk(text, size=300, overlap=60)

    assert len(parts) > 1 and all(len(part) <= 300 for part in parts)
    assert all(part.endswith(".") for part in parts)
    for n in range(60):
        assert any(f"number {n} " in part for part in parts)
    assert kb.chunk("x" * 700, size=300, overlap=50)[0] == "x" * 300


def test_label_sections_keep_source_version_and_date():
    label = {
        "set_id": "0cbce382-9c88-4f58-ae0f-532a841e8f95",
        "version": 20,
        "effective_time": "20250617",
        "contraindications": ["  Pregnancy.  ", "Bleeding   tendencies."],
        "drug_interactions": ["NSAIDs increase the risk of bleeding."],
        "description": ["not used"],
    }

    sections = kb.label_sections("warfarin", label)

    assert [s.section for s in sections] == ["contraindications", "drug_interactions"]
    assert sections[0].text == "Pregnancy. Bleeding tendencies."
    assert sections[0].effective == date(2025, 6, 17)
    assert sections[0].source_version == "0cbce382-9c88-4f58-ae0f-532a841e8f95 v20"
    assert "setid=0cbce382" in sections[0].url


@pytest.fixture
def session(database_url, alembic_config):
    command.upgrade(alembic_config, "head")
    engine = create_engine(database_url)
    with Session(engine) as session:
        for ingredient, (drug_class, _) in catalog.DRUGS.items():
            session.add(m.Drug(ingredient=ingredient, drug_class=drug_class))
        session.flush()
        seed_curated(session)
        yield session
    engine.dispose()


def drug(session, ingredient):
    return session.scalar(select(m.Drug).where(m.Drug.ingredient == ingredient))


def check(session, proposed, taken=(), conditions=()):
    patient = Patient(
        age_years=40,
        medicines=tuple(medicine_of(drug(session, name)) for name in taken),
        conditions=tuple(Condition(code, code) for code in conditions),
    )
    proposal = Proposal(medicine_of(drug(session, proposed)), 100, 1)
    return run_checks(patient, proposal, load_knowledge(session))


def interaction_codes(result):
    return [f.rule_code for f in result.findings if f.kind.value == "interaction"]


def test_ddinter_rules_are_loaded_with_source_version_and_level(session):
    report = kb.load_ddinter(session, pairs(), version="2026-12-05 download", released=RELEASED)

    assert report.added == 8 and report.by_level == {"critical": 4, "review": 3, "informational": 1}
    rule = session.scalar(select(m.Rule).where(m.Rule.code == "DDI-1079-1095"))
    assert (rule.severity, rule.source, rule.source_version, rule.source_date) == (
        m.Severity.CRITICAL,
        "DDInter 2.0",
        "2026-12-05 download",
        RELEASED,
    )


def test_review_findings_of_the_starter_set_are_fixed(session):
    kb.load_ddinter(session, pairs(), version="v", released=RELEASED)

    # ACE inhibitor + ARB (dual RAAS blockade) is now caught.
    result = check(session, "losartan", taken=["lisinopril"])
    assert interaction_codes(result) == ["DDI-1079-1095"]
    assert result.findings[0].level == Level.CRITICAL
    # Warfarin and apixaban with an NSAID now have the same level.
    assert check(session, "ibuprofen", taken=["warfarin"]).findings[0].level == Level.CRITICAL
    assert check(session, "ibuprofen", taken=["apixaban"]).findings[0].level == Level.CRITICAL


def test_one_conflict_never_gives_two_alerts(session):
    report = kb.load_ddinter(session, pairs(), version="v", released=RELEASED)

    # DDInter rates warfarin + ibuprofen as the curated rule does (critical): the curated
    # rule stays, with its own text and source, and the DDInter rule is kept off.
    result = check(session, "ibuprofen", taken=["warfarin"])
    assert interaction_codes(result) == ["IX-001"]
    assert "platelets" in result.findings[0].mechanism
    assert "DDI-900-1951" in report.ddinter_kept_off
    # DDInter rates apixaban + ibuprofen higher (Major) than the curated rule (review):
    # the DDInter rule replaces it, with DDInter's own text.
    result = check(session, "ibuprofen", taken=["apixaban"])
    assert interaction_codes(result) == ["DDI-108-900"]
    assert result.findings[0].mechanism == kb.GENERIC_TEXT[m.Severity.CRITICAL][0]
    assert "IX-002" in report.curated_switched_off
    # A curated pair that DDInter does not cover in this file still works.
    assert check(session, "clarithromycin", taken=["simvastatin"]).findings


def rule(session, code):
    return session.scalar(select(m.Rule).where(m.Rule.code == code))


def test_every_active_rule_keeps_its_own_level_text_and_source(session):
    # Moderate in DDInter, critical in the curated set: the more severe curated rule stays.
    text = (
        "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n"
        "DDInter1951,Warfarin,DDInter1230,Naproxen,Moderate\n"
    )
    kb.load_ddinter(session, pairs(text), version="v", released=RELEASED)

    result = check(session, "naproxen", taken=["warfarin"])

    assert interaction_codes(result) == ["IX-010"]
    finding = result.findings[0]
    assert finding.level == Level.CRITICAL and "DDInter" not in finding.source.name
    ddinter = rule(session, "DDI-1230-1951")
    assert ddinter.active is False and ddinter.severity == m.Severity.REVIEW
    assert ddinter.mechanism == kb.GENERIC_TEXT[m.Severity.REVIEW][0]  # never the team's text
    for loaded in session.scalars(select(m.Rule).where(m.Rule.source == kb.DDINTER_SOURCE)):
        assert (loaded.mechanism, loaded.recommendation) == kb.GENERIC_TEXT[loaded.severity]


def test_an_unknown_ddinter_pair_never_replaces_a_curated_rule(session):
    text = (
        "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n"
        "DDInter1951,Warfarin,DDInter1650,Sertraline,Unknown\n"
    )
    report = kb.load_ddinter(
        session, pairs(text), version="v", released=RELEASED, include_unknown=True
    )

    result = check(session, "sertraline", taken=["warfarin"])

    assert interaction_codes(result) == ["IX-036"]
    assert result.findings[0].level == Level.REVIEW
    assert report.curated_switched_off == []
    assert rule(session, "DDI-1650-1951").active is False


def test_of_duplicate_rows_the_most_severe_rating_wins():
    text = (
        "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n"
        "DDInter1,Warfarin,DDInter2,Ibuprofen,Unknown\n"
        "DDInter1,Warfarin,DDInter2,Ibuprofen,Minor\n"
        "DDInter2,Ibuprofen,DDInter1,Warfarin,Major\n"
        "DDInter1,Warfarin,DDInter2,Ibuprofen,Moderate\n"
    )

    selected = kb.select_pairs(pairs(text), set(catalog.DRUGS), include_unknown=True)

    assert selected[frozenset({"warfarin", "ibuprofen"})].level == "major"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "<!doctype html><html><body>Service unavailable</body></html>",
        "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n",  # header, no rows
        "DDInterID_A,Drug_A,Drug_B,Level\nDDInter1,Warfarin,Ibuprofen,Major\n",
        "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\nDDInter1,Warfarin,,,Major\n",
    ],
)
def test_an_empty_or_broken_ddinter_file_is_refused(text):
    with pytest.raises(kb.KnowledgeError):
        kb.read_ddinter(io.StringIO(text), "file C")


def test_a_load_that_would_switch_off_many_rules_is_refused(session):
    rows = [
        f"DDInter{n},Warfarin,DDInter{n + 1000},{other},Major"
        for n, other in enumerate(
            [
                "Clarithromycin",
                "Azithromycin",
                "Ciprofloxacin",
                "Levofloxacin",
                "Levothyroxine",
                "Carbamazepine",
                "Simvastatin",
                "Atorvastatin",
                "Metformin",
                "Cetirizine",
            ],
            start=1,
        )
    ]
    full = "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n" + "\n".join(rows) + "\n"
    kb.load_ddinter(session, pairs(full), version="v1", released=RELEASED)
    active = session.scalar(
        select(func.count()).where(m.Rule.source == kb.DDINTER_SOURCE, m.Rule.active.is_(True))
    )
    truncated = "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n" + rows[0] + "\n"

    with pytest.raises(kb.KnowledgeError, match="--allow-mass-deactivation"):
        kb.load_ddinter(session, pairs(truncated), version="v2", released=RELEASED)
    still = session.scalar(
        select(func.count()).where(m.Rule.source == kb.DDINTER_SOURCE, m.Rule.active.is_(True))
    )
    assert still == active  # nothing was changed

    report = kb.load_ddinter(
        session, pairs(truncated), version="v2", released=RELEASED, allow_mass_deactivation=True
    )
    assert report.deactivated >= 6


def test_reloading_is_idempotent_and_a_dropped_pair_is_switched_off(session):
    kb.load_ddinter(session, pairs(), version="v1", released=RELEASED)
    again = kb.load_ddinter(session, pairs(), version="v1", released=RELEASED)
    assert (again.added, again.updated, again.deactivated) == (0, 0, 0)

    without = "\n".join(line for line in DDINTER_CSV.splitlines() if "Losartan" not in line)
    newer = kb.load_ddinter(session, pairs(without), version="v2", released=date(2027, 1, 1))

    assert newer.deactivated == 1
    assert check(session, "losartan", taken=["lisinopril"]).findings == ()
    total = session.scalar(select(func.count()).where(m.Rule.code == "DDI-1079-1095"))
    assert total == 1  # kept for old alerts, only switched off


def test_curated_sync_updates_seeded_rules_and_kidney_levels(session):
    rule = session.scalar(select(m.Rule).where(m.Rule.code == "CI-013"))
    rule.severity = m.Severity.INFORMATIONAL  # as if seeded long ago
    kb.sync_curated(session)

    assert rule.severity == m.Severity.REVIEW and rule.source_version == "0.2"
    early = check(session, "metformin", conditions=["N18.2"])
    late = check(session, "metformin", conditions=["N18.4"])
    assert [f.level for f in early.findings] == [Level.REVIEW]
    # The narrower N18.4 rule replaces the N18 rule: one critical alert, not two.
    assert [f.level for f in late.findings] == [Level.CRITICAL]
    limit = session.scalar(
        select(m.DoseLimit).where(m.DoseLimit.drug_id == drug(session, "azithromycin").id)
    )
    assert limit.max_single_mg == 1000


def fake_embed(texts):
    """Deterministic 1024-dimensional vectors: one active position per text."""
    vectors = []
    for text in texts:
        vector = [0.0] * kb.EMBEDDING_DIMENSION
        vector[int(hashlib.sha256(text.encode()).hexdigest(), 16) % kb.EMBEDDING_DIMENSION] = 1.0
        vectors.append(vector)
    return vectors


def label(ingredient, text):
    section = "drug_interactions"
    return kb.LabelSection(ingredient, section, text, "set-" + ingredient, "3", RELEASED)


def test_label_passages_are_stored_with_vectors_and_found_again(session):
    sections = [
        label("warfarin", "NSAIDs increase the risk of bleeding with warfarin."),
        label("simvastatin", "Clarithromycin is contraindicated with simvastatin."),
        label("unknown-drug", "Not ours."),
    ]

    counts = kb.load_labels(session, sections, embed=fake_embed)
    again = kb.load_labels(session, sections, embed=fake_embed)

    assert counts == again == {"simvastatin": 1, "warfarin": 1}
    assert session.scalar(select(func.count()).select_from(m.LabelChunk)) == 2
    target = "Clarithromycin is contraindicated with simvastatin."
    ids = [drug(session, "warfarin").id, drug(session, "simvastatin").id]
    best, distance = kb.nearest_passages(session, fake_embed([target])[0], ids)[0]
    assert best.content == target and distance == pytest.approx(0.0)
    assert best.source == "openFDA drug label" and best.source_version == "set-simvastatin v3"


def test_a_substance_without_a_current_label_loses_its_old_passages(session):
    kb.load_labels(
        session,
        [label("warfarin", "Old warfarin text."), label("simvastatin", "Old statin text.")],
    )

    # The next run finds no label for warfarin and only an unused section for simvastatin.
    counts = kb.load_labels(session, [], checked=["warfarin", "simvastatin", "unknown-drug"])

    assert counts == {"simvastatin": 0, "warfarin": 0}
    assert session.scalar(select(func.count()).select_from(m.LabelChunk)) == 0


def test_substances_that_were_not_looked_up_keep_their_passages(session):
    kb.load_labels(session, [label("warfarin", "Warfarin text.")])

    kb.load_labels(session, [label("simvastatin", "Statin text.")], checked=["simvastatin"])

    kept = session.scalars(select(m.LabelChunk.content).order_by(m.LabelChunk.content)).all()
    assert kept == ["Statin text.", "Warfarin text."]


def test_vectors_of_the_wrong_size_are_refused(session):
    with pytest.raises(ValueError, match="1024"):
        kb.load_labels(session, [label("warfarin", "Text.")], embed=lambda texts: [[0.1] * 768])


def test_passages_can_be_stored_without_vectors(session):
    kb.load_labels(session, [label("warfarin", "Text.")])

    stored = session.scalar(select(m.LabelChunk))
    assert stored.embedding is None and stored.source_url.endswith("set-warfarin")


def test_specific_contraindication_wins_only_for_the_same_target():
    """Engine level, no database: N18.4 replaces N18 for each substance or class."""
    stage4 = Patient(age_years=50, conditions=(Condition("CKD 4", "N18.4"),))
    stage2 = Patient(age_years=50, conditions=(Condition("CKD 2", "N18.2"),))

    def levels(patient, ingredient):
        proposal = Proposal(medicine(ingredient), 100, 2)
        found = run_checks(patient, proposal, KNOWLEDGE).findings
        return [(f.rule_code, f.level) for f in found if f.kind.value == "contraindication"]

    assert levels(stage4, "metformin") == [("CI-032", Level.CRITICAL)]
    assert levels(stage2, "metformin") == [("CI-013", Level.REVIEW)]
    assert levels(stage4, "ibuprofen") == [("CI-034", Level.CRITICAL)]
    assert levels(stage2, "ibuprofen") == [("CI-006", Level.REVIEW)]
    # Cetirizine has only the N18 rule, so it still reports at stage 4.
    assert levels(stage4, "cetirizine") == [("CI-028", Level.REVIEW)]


def test_the_newest_label_of_the_plain_substance_is_chosen():
    """data/load_knowledge.py against a fake openFDA answer."""
    import httpx
    import load_knowledge

    results = [
        {"effective_time": "20240101", "openfda": {"generic_name": ["ACETAMINOPHEN"]}, "id": "old"},
        {"effective_time": "20260101", "openfda": {"generic_name": ["ACETAMINOPHEN"]}, "id": "new"},
        {
            "effective_time": "20261001",
            "openfda": {"generic_name": ["ACETAMINOPHEN AND CODEINE PHOSPHATE"]},
            "id": "combination",
        },
    ]
    seen = []

    def handle(request):
        seen.append(request.url.params)
        return httpx.Response(200, json={"results": results})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        label = load_knowledge.newest_label(client, "paracetamol")

    assert label["id"] == "new"
    assert '"acetaminophen"' in seen[0]["search"]  # the US name is used for the search
    # openFDA is asked for the newest labels first, so the limit cannot cut the latest off.
    assert seen[0]["sort"] == "effective_time:desc"
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))) as client:
        assert load_knowledge.newest_label(client, "salbutamol") is None


def test_a_label_for_the_outpatient_route_is_preferred():
    import httpx
    import load_knowledge

    def label(id_, time, route):
        return {
            "id": id_,
            "effective_time": time,
            "openfda": {"generic_name": ["ACETAMINOPHEN"], "route": [route]},
        }

    results = [label("oral", "20250101", "ORAL"), label("infusion", "20260601", "INTRAVENOUS")]
    answer = httpx.MockTransport(lambda r: httpx.Response(200, json={"results": results}))
    with httpx.Client(transport=answer) as client:
        assert load_knowledge.newest_label(client, "paracetamol")["id"] == "oral"

    only_iv = [results[1]]
    answer = httpx.MockTransport(lambda r: httpx.Response(200, json={"results": only_iv}))
    with httpx.Client(transport=answer) as client:  # no oral label: the newest one is used
        assert load_knowledge.newest_label(client, "paracetamol")["id"] == "infusion"
