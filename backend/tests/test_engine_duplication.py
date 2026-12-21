import pytest
from engine_support import (
    CLASSES,
    INGREDIENTS,
    KNOWLEDGE,
    drug_class,
    members,
    patient,
    proposal,
)

from app.engine.checks import check_duplication
from app.engine.types import Kind, Level, Medicine, Patient, Proposal

SAME_CLASS = [(a, b) for cls in CLASSES for a in members(cls) for b in members(cls) if a != b]

UNRELATED = ["paracetamol", "cetirizine", "metformin", "warfarin", "salbutamol", "levothyroxine"]
NEGATIVE = [(a, b) for a in UNRELATED for b in UNRELATED if a != b]


def run(takes, proposed):
    return check_duplication(patient(takes=[takes]), proposal(proposed), KNOWLEDGE)


@pytest.mark.parametrize("ingredient", INGREDIENTS)
def test_the_same_substance_twice_is_critical(ingredient):
    findings, gaps = run(ingredient, ingredient)

    assert [f.level for f in findings] == [Level.CRITICAL]
    assert findings[0].kind == Kind.DUPLICATION and gaps == []


@pytest.mark.parametrize(("taken", "proposed"), SAME_CLASS)
def test_two_medicines_of_one_class_ask_for_review(taken, proposed):
    findings, gaps = run(taken, proposed)

    assert [f.level for f in findings] == [Level.REVIEW]
    assert findings[0].rule_code == "DUP-CLASS" and gaps == []


@pytest.mark.parametrize(("taken", "proposed"), NEGATIVE)
def test_medicines_of_different_classes_are_not_duplicates(taken, proposed):
    assert drug_class(taken) != drug_class(proposed)  # guards the test data itself

    assert run(taken, proposed) == ([], [])


def test_there_are_enough_cases_for_the_acceptance_criterion():
    assert len(INGREDIENTS) + len(SAME_CLASS) >= 20 and len(NEGATIVE) >= 20


def test_a_combined_cold_powder_with_paracetamol_is_flagged():
    cold_powder = Medicine("cold powder", ("paracetamol", "phenylephrine"), frozenset())
    chart = Patient(age_years=30, medicines=(cold_powder,))

    findings, _ = check_duplication(chart, proposal("paracetamol"), KNOWLEDGE)

    assert [f.level for f in findings] == [Level.CRITICAL]
    assert findings[0].conflicting == "cold powder" and "paracetamol" in findings[0].mechanism


def test_the_same_substance_under_a_brand_name_is_flagged():
    brand = Medicine("Панадол", ("paracetamol",), frozenset({"analgesic"}))
    chart = Patient(age_years=30, medicines=(brand,))

    findings, _ = check_duplication(chart, proposal("paracetamol"), KNOWLEDGE)

    assert [f.rule_code for f in findings] == ["DUP-SUBSTANCE"]


def test_every_medicine_of_the_patient_is_compared():
    findings, _ = check_duplication(
        patient(takes=["ibuprofen", "diclofenac", "cetirizine"]), proposal("naproxen"), KNOWLEDGE
    )

    assert {f.conflicting for f in findings} == {"ibuprofen", "diclofenac"}


def test_a_patient_without_medicines_has_no_duplicates():
    assert check_duplication(patient(), proposal("naproxen"), KNOWLEDGE) == ([], [])


def test_a_proposal_that_is_not_mapped_gives_a_gap():
    unknown = Proposal(Medicine("unknown syrup", ()), 5, 2)

    findings, gaps = check_duplication(patient(takes=["ibuprofen"]), unknown, KNOWLEDGE)

    assert findings == [] and [g.kind for g in gaps] == [Kind.DUPLICATION]


def test_a_medicine_of_the_patient_that_is_not_mapped_gives_a_gap():
    chart = Patient(age_years=30, medicines=(Medicine("home remedy", ()),))

    findings, gaps = check_duplication(chart, proposal("ibuprofen"), KNOWLEDGE)

    assert findings == [] and "home remedy" in gaps[0].reason


def test_unknown_classes_give_a_gap_when_the_substances_differ():
    classless = Medicine("herbal mix", ("valerian",), frozenset())
    chart = Patient(age_years=30, medicines=(classless,))

    findings, gaps = check_duplication(chart, proposal("ibuprofen"), KNOWLEDGE)

    assert findings == [] and len(gaps) == 1
