import ast
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from engine_support import KNOWLEDGE, allergy_to_class, patient, proposal

import app.engine
from app.engine.curated import INTERACTION_RULES
from app.engine.engine import run_checks
from app.engine.types import (
    Allergy,
    Condition,
    DoseStatus,
    Knowledge,
    Level,
    Medicine,
    Patient,
    Proposal,
    Summary,
)

CRITICAL_PAIRS = [r for r in INTERACTION_RULES if r.level == Level.CRITICAL]


def test_a_healthy_adult_with_a_plain_proposal_has_no_findings():
    result = run_checks(patient(), proposal("paracetamol", 500, 3), KNOWLEDGE)

    assert result.summary == Summary.NO_FINDINGS
    assert result.findings == () and result.gaps == ()
    assert result.dose_status == DoseStatus.WITHIN_RANGE


def test_the_interview_scenario_penicillin_allergy_and_amoxicillin_is_critical():
    chart = patient(allergic_to=[Allergy("Пенициллины", drug_class="penicillin")])

    result = run_checks(chart, proposal("amoxicillin", 500, 3), KNOWLEDGE)

    assert result.summary == Summary.ALERTS
    assert result.findings[0].level == Level.CRITICAL


def test_findings_come_critical_first_then_review_then_informational():
    chart = patient(
        takes=["warfarin", "omeprazole", "ibuprofen"],
        allergic_to=[allergy_to_class("nsaid")],
        conditions=["K29.5"],
    )

    result = run_checks(chart, proposal("naproxen", 500, 2), KNOWLEDGE)

    levels = [f.level for f in result.findings]
    assert levels == sorted(levels, key=list(Level).index)
    assert levels[0] == Level.CRITICAL and Level.REVIEW in levels


def test_recall_on_the_critical_interaction_scenarios_is_complete():
    detected = 0
    for rule in CRITICAL_PAIRS:
        result = run_checks(
            patient(takes=[rule.other_ingredient]), proposal(rule.ingredient, 1, 1), KNOWLEDGE
        )
        detected += any(
            f.rule_code == rule.code and f.level == Level.CRITICAL for f in result.findings
        )

    assert len(CRITICAL_PAIRS) >= 5  # the scenario set is not trivial
    assert detected / len(CRITICAL_PAIRS) >= 0.95


def test_the_same_input_gives_the_same_output_in_the_same_order():
    chart = patient(takes=["warfarin", "sertraline", "ibuprofen"], conditions=["K29.5", "I10"])
    shuffled = patient(takes=["ibuprofen", "warfarin", "sertraline"], conditions=["I10", "K29.5"])

    first = run_checks(chart, proposal("naproxen", 500, 2), KNOWLEDGE)

    assert first == run_checks(chart, proposal("naproxen", 500, 2), KNOWLEDGE)
    assert first.findings == run_checks(shuffled, proposal("naproxen", 500, 2), KNOWLEDGE).findings


def test_missing_data_are_never_reported_as_no_risk():
    unknown = Proposal(Medicine("unknown syrup", ()), 5, 2)

    result = run_checks(patient(), unknown, KNOWLEDGE)

    assert result.findings == ()
    assert result.summary == Summary.INSUFFICIENT_DATA
    assert result.summary != Summary.NO_FINDINGS and len(result.gaps) >= 4


def test_an_unmapped_home_medicine_gives_insufficient_data_when_nothing_else_is_found():
    chart = Patient(age_years=40, medicines=(Medicine("home remedy", ()),))

    result = run_checks(chart, proposal("paracetamol", 500, 3), KNOWLEDGE)

    assert result.summary == Summary.INSUFFICIENT_DATA


def test_findings_and_gaps_can_come_together():
    chart = Patient(
        age_years=40,
        medicines=(Medicine("home remedy", ()),),
        conditions=(Condition("гастрит", "K29.5"),),
    )

    result = run_checks(chart, proposal("ibuprofen", 400, 3), KNOWLEDGE)

    assert result.summary == Summary.ALERTS and result.gaps


def test_a_child_gets_insufficient_data_not_a_dose_verdict():
    result = run_checks(patient(age=9), proposal("paracetamol", 250, 3), KNOWLEDGE)

    assert result.summary == Summary.INSUFFICIENT_DATA
    assert result.dose_status == DoseStatus.RANGE_NOT_AVAILABLE


def test_identical_gaps_are_reported_once():
    result = run_checks(patient(), Proposal(Medicine("x", ()), 1, 1), KNOWLEDGE)

    assert len(result.gaps) == len(set(result.gaps))


def test_only_informational_findings_start_collapsed():
    chart = patient(takes=["warfarin", "omeprazole"], conditions=["K29.5"])

    result = run_checks(chart, proposal("ibuprofen", 400, 3), KNOWLEDGE)

    for finding in result.findings:
        assert finding.collapsed_by_default == (finding.level == Level.INFORMATIONAL)
    assert not any(f.collapsed_by_default for f in result.findings if f.level == Level.CRITICAL)


def test_every_finding_has_exactly_one_level_and_all_elements():
    chart = patient(
        takes=["warfarin"], allergic_to=[allergy_to_class("nsaid")], conditions=["K29.5"]
    )

    result = run_checks(chart, proposal("ibuprofen", 400, 3), KNOWLEDGE)

    assert result.findings
    for finding in result.findings:
        assert isinstance(finding.level, Level)
        assert finding.proposed and finding.conflicting and finding.patient_factor
        assert finding.mechanism and finding.recommendation and finding.rule_code
        assert finding.source.name and finding.source.version and finding.source.date


def test_the_engine_imports_no_database_web_or_language_model_code():
    allowed_roots = {"dataclasses", "datetime", "enum"}
    for path in Path(app.engine.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                roots = {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots = {(node.module or "").split(".")[0]}
            else:
                continue
            assert roots <= allowed_roots, f"{path.name} imports {roots - allowed_roots}"


def test_the_inputs_cannot_be_changed_by_a_run():
    chart = patient(takes=["warfarin"])
    plan = proposal("ibuprofen", 400, 3)

    run_checks(chart, plan, KNOWLEDGE)

    with pytest.raises(FrozenInstanceError):
        chart.age_years = 1
    with pytest.raises(FrozenInstanceError):
        plan.dose_mg = 1


def test_an_empty_knowledge_base_gives_insufficient_data_not_no_findings():
    empty = Knowledge()

    result = run_checks(patient(), proposal("paracetamol", 500, 3), empty)

    assert result.findings == ()
    assert result.summary == Summary.INSUFFICIENT_DATA
    assert {g.kind.value for g in result.gaps} >= {"interaction", "contraindication"}


def test_a_knowledge_base_with_rules_adds_no_such_gap():
    result = run_checks(patient(), proposal("paracetamol", 500, 3), KNOWLEDGE)

    assert result.gaps == ()
