import pytest
from engine_support import KNOWLEDGE, members, patient, proposal

from app.engine.checks import _condition_matches, check_contraindications
from app.engine.curated import CONTRAINDICATION_RULES
from app.engine.types import Condition, Kind, Level, Medicine, Patient, Proposal


def concrete(code):
    """A code a real chart would hold for a rule written at category level."""
    return code if "." in code else code + ".9"


def drugs_of(rule):
    return [rule.ingredient] if rule.ingredient else members(rule.drug_class)


# one case for every drug a rule covers
POSITIVE = [(rule, drug) for rule in CONTRAINDICATION_RULES for drug in drugs_of(rule)]

NEGATIVE = [
    (drug, code)
    for drug in ("paracetamol", "cetirizine", "omeprazole", "amoxicillin", "azithromycin")
    for code in ("K29.5", "I10", "I50.9", "E11.9", "J45.9")
]


def run(drug, *codes):
    return check_contraindications(patient(conditions=codes), proposal(drug), KNOWLEDGE)


@pytest.mark.parametrize(("rule", "drug"), POSITIVE, ids=lambda v: getattr(v, "code", v))
def test_a_diagnosis_with_a_rule_raises_the_alert(rule, drug):
    findings, gaps = run(drug, concrete(rule.condition_code))

    alert = next(f for f in findings if f.rule_code == rule.code)
    assert alert.kind == Kind.CONTRAINDICATION and alert.level == rule.level
    assert gaps == []


def test_there_are_enough_cases_for_the_acceptance_criterion():
    assert len(POSITIVE) >= 20 and len(NEGATIVE) >= 20


@pytest.mark.parametrize(("drug", "code"), NEGATIVE)
def test_a_diagnosis_without_a_rule_raises_nothing(drug, code):
    findings, gaps = run(drug, code)

    assert (findings, gaps) == ([], [])


@pytest.mark.parametrize("drug", members("nsaid"))
def test_an_nsaid_with_gastritis_raises_an_alert(drug):
    findings, _ = run(drug, "K29.5")

    assert [f.level for f in findings] == [Level.REVIEW]
    assert findings[0].patient_factor == "Diagnosis K29.5 (K29.5)"


@pytest.mark.parametrize(
    ("patient_code", "rule_code", "expected"),
    [
        ("K29.5", "K29", True),
        ("K29", "K29", True),
        ("k29.5", "K29", True),
        (" K29.5 ", "K29", True),
        ("I10", "I10", True),
        ("I100", "I10", False),
        ("I1", "I10", False),
        ("K2", "K29", False),
        ("K290", "K29", False),
        ("E87.51", "E87.5", False),
    ],
)
def test_a_category_covers_its_subcodes_and_nothing_else(patient_code, rule_code, expected):
    assert _condition_matches(patient_code, rule_code) is expected


def test_a_diagnosis_without_a_code_gives_a_gap_not_silence():
    chart = Patient(age_years=50, conditions=(Condition("гастрит"),))

    findings, gaps = check_contraindications(chart, proposal("ibuprofen"), KNOWLEDGE)

    assert findings == []
    assert [g.kind for g in gaps] == [Kind.CONTRAINDICATION] and "гастрит" in gaps[0].reason


def test_every_diagnosis_is_checked():
    findings, _ = run("ibuprofen", "K29.5", "I10", "E11.9")

    assert {f.conflicting for f in findings} == {"K29.5", "I10"}


def test_a_proposal_that_is_not_mapped_gives_a_gap():
    unknown = Proposal(Medicine("unknown syrup", ()), 5, 2)

    findings, gaps = check_contraindications(patient(conditions=["K29.5"]), unknown, KNOWLEDGE)

    assert findings == [] and [g.kind for g in gaps] == [Kind.CONTRAINDICATION]


def test_a_patient_without_diagnoses_has_nothing_to_check():
    assert check_contraindications(patient(), proposal("ibuprofen"), KNOWLEDGE) == ([], [])


def test_an_ingredient_rule_applies_to_that_substance_only():
    diclofenac, _ = run("diclofenac", "I25.1")
    ibuprofen, _ = run("ibuprofen", "I25.1")

    assert [f.level for f in diclofenac] == [Level.CRITICAL]
    assert ibuprofen == []
