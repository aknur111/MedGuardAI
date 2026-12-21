import pytest
from engine_support import KNOWLEDGE, medicine, patient, proposal

from app.engine.checks import check_interactions
from app.engine.curated import INTERACTION_RULES
from app.engine.types import Kind, Medicine, Patient, Proposal

PAIRS = {frozenset({r.ingredient, r.other_ingredient}) for r in INTERACTION_RULES}

# Pairs that the curated set has no rule for. The engine must stay silent about them.
NEGATIVE_PAIRS = [
    ("cetirizine", "warfarin"),
    ("cetirizine", "ibuprofen"),
    ("cetirizine", "lisinopril"),
    ("cetirizine", "metformin"),
    ("salbutamol", "lisinopril"),
    ("salbutamol", "warfarin"),
    ("salbutamol", "ibuprofen"),
    ("salbutamol", "atorvastatin"),
    ("paracetamol", "atorvastatin"),
    ("paracetamol", "metformin"),
    ("paracetamol", "lisinopril"),
    ("paracetamol", "cetirizine"),
    ("amoxicillin", "ibuprofen"),
    ("amoxicillin", "lisinopril"),
    ("amoxicillin", "atorvastatin"),
    ("amoxicillin", "cetirizine"),
    ("azithromycin", "ibuprofen"),
    ("azithromycin", "metformin"),
    ("cefuroxime", "ibuprofen"),
    ("cefuroxime", "metformin"),
    ("levothyroxine", "cetirizine"),
    ("levothyroxine", "ibuprofen"),
    ("atorvastatin", "metformin"),
    ("losartan", "omeprazole"),
    ("sertraline", "cetirizine"),
]


def found(takes, proposed):
    findings, gaps = check_interactions(patient(takes=[takes]), proposal(proposed), KNOWLEDGE)
    return findings, gaps


def test_there_are_enough_curated_pairs_for_the_acceptance_criterion():
    assert len(PAIRS) >= 20


@pytest.mark.parametrize("rule", INTERACTION_RULES, ids=lambda r: r.code)
def test_every_curated_pair_raises_its_alert(rule):
    findings, gaps = found(rule.other_ingredient, rule.ingredient)

    assert any(f.rule_code == rule.code for f in findings)
    alert = next(f for f in findings if f.rule_code == rule.code)
    assert alert.kind == Kind.INTERACTION
    assert alert.level == rule.level
    assert gaps == []


@pytest.mark.parametrize("rule", INTERACTION_RULES, ids=lambda r: r.code)
def test_the_order_of_the_pair_does_not_matter(rule):
    findings, _ = found(rule.ingredient, rule.other_ingredient)

    assert any(f.rule_code == rule.code for f in findings)


@pytest.mark.parametrize(("first", "second"), NEGATIVE_PAIRS)
def test_pairs_without_a_rule_raise_nothing(first, second):
    assert frozenset({first, second}) not in PAIRS  # guards the test data itself

    findings, gaps = found(first, second)

    assert findings == []
    assert gaps == []


def test_there_are_enough_negative_pairs_for_the_acceptance_criterion():
    assert len(NEGATIVE_PAIRS) >= 20


def test_the_same_substance_is_not_an_interaction():
    findings, _ = found("warfarin", "warfarin")

    assert findings == []


def test_a_patient_without_medicines_has_nothing_to_interact_with():
    findings, gaps = check_interactions(patient(), proposal("warfarin"), KNOWLEDGE)

    assert (findings, gaps) == ([], [])


def test_each_medicine_of_the_patient_is_checked():
    patient_with_three = patient(takes=["ibuprofen", "sertraline", "cetirizine"])

    findings, _ = check_interactions(patient_with_three, proposal("warfarin"), KNOWLEDGE)

    assert {f.conflicting for f in findings} == {"ibuprofen", "sertraline"}


def test_an_alert_carries_every_element_of_fr_28():
    findings, _ = found("ibuprofen", "warfarin")

    alert = findings[0]
    assert alert.level and alert.proposed == "warfarin" and alert.conflicting == "ibuprofen"
    assert alert.mechanism and alert.recommendation and alert.patient_factor
    assert alert.source.name and alert.source.version and alert.source.date


def test_a_combined_product_is_checked_by_each_ingredient():
    cold_powder = Medicine("cold powder", ("paracetamol", "ibuprofen"), frozenset())
    on_warfarin = patient(takes=["warfarin"])

    findings, _ = check_interactions(on_warfarin, Proposal(cold_powder, 1, 1), KNOWLEDGE)

    assert any(f.conflicting == "warfarin" for f in findings)


def test_a_proposal_that_is_not_mapped_gives_a_gap_and_no_findings():
    unknown = Medicine("unknown syrup", ())
    unmapped = Proposal(unknown, 5, 2)

    findings, gaps = check_interactions(patient(takes=["warfarin"]), unmapped, KNOWLEDGE)

    assert findings == []
    assert [g.kind for g in gaps] == [Kind.INTERACTION]


def test_a_medicine_of_the_patient_that_is_not_mapped_gives_a_gap():
    history = Patient(age_years=40, medicines=(Medicine("home remedy", ()), medicine("ibuprofen")))

    findings, gaps = check_interactions(history, proposal("warfarin"), KNOWLEDGE)

    assert [f.conflicting for f in findings] == ["ibuprofen"]
    assert len(gaps) == 1 and "home remedy" in gaps[0].reason
