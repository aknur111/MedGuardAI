import pytest
from engine_support import (
    CLASSES,
    INGREDIENTS,
    KNOWLEDGE,
    allergy_to_class,
    allergy_to_substance,
    drug_class,
    members,
    patient,
    proposal,
)

from app.engine.checks import check_allergies
from app.engine.curated import ALLERGY_RULES
from app.engine.types import Allergy, Kind, Level, Medicine, Patient, Proposal

# Same class, different substance: every ordered pair inside a class with two or more members.
SAME_CLASS = [(a, b) for cls in CLASSES for a in members(cls) for b in members(cls) if a != b]

# Class allergy that must stay quiet for a medicine of an unrelated class.
NEGATIVE = [
    (allergy_class, other)
    for allergy_class in ("penicillin", "nsaid", "macrolide", "cephalosporin", "statin")
    for other in ("paracetamol", "cetirizine", "metformin", "warfarin", "salbutamol")
]


def run(allergy, proposed):
    return check_allergies(patient(allergic_to=[allergy]), proposal(proposed), KNOWLEDGE)


@pytest.mark.parametrize("ingredient", INGREDIENTS)
def test_allergy_to_a_substance_blocks_the_same_substance(ingredient):
    findings, gaps = run(allergy_to_substance(ingredient), ingredient)

    assert [f.level for f in findings] == [Level.CRITICAL]
    assert findings[0].kind == Kind.ALLERGY and gaps == []


@pytest.mark.parametrize(("known", "proposed"), SAME_CLASS)
def test_allergy_to_one_substance_blocks_the_class(known, proposed):
    findings, _ = run(allergy_to_substance(known), proposed)

    assert [f.level for f in findings] == [Level.CRITICAL]
    assert findings[0].rule_code == "ALG-CLASS"


@pytest.mark.parametrize("class_name", CLASSES)
def test_allergy_to_a_class_blocks_every_member(class_name):
    for ingredient in members(class_name):
        findings, _ = run(allergy_to_class(class_name), ingredient)

        assert [f.level for f in findings] == [Level.CRITICAL]


def test_the_penicillin_and_amoxicillin_case_from_the_interview_is_critical():
    findings, _ = run(Allergy("Пенициллины", drug_class="penicillin"), "amoxicillin")

    assert [f.level for f in findings] == [Level.CRITICAL]
    assert findings[0].patient_factor == "Allergy to Пенициллины"


@pytest.mark.parametrize(("allergic_class", "proposed"), NEGATIVE)
def test_an_allergy_does_not_block_an_unrelated_class(allergic_class, proposed):
    assert drug_class(proposed) != allergic_class  # guards the test data itself

    findings, gaps = run(allergy_to_class(allergic_class), proposed)

    assert (findings, gaps) == ([], [])


def test_there_are_enough_cases_for_the_acceptance_criterion():
    positives = len(INGREDIENTS) + len(SAME_CLASS) + len(CLASSES)
    assert positives >= 20 and len(NEGATIVE) >= 20


@pytest.mark.parametrize(
    ("allergic_class", "proposed"), [("penicillin", "cefuroxime"), ("cephalosporin", "amoxicillin")]
)
def test_cross_reactive_classes_ask_for_review(allergic_class, proposed):
    findings, _ = run(allergy_to_class(allergic_class), proposed)

    assert [f.level for f in findings] == [Level.REVIEW]
    assert findings[0].rule_code in {r.code for r in ALLERGY_RULES}


def test_a_substance_allergy_to_a_penicillin_also_reaches_cephalosporins_for_review():
    findings, _ = run(allergy_to_substance("amoxicillin"), "cefuroxime")

    assert [f.level for f in findings] == [Level.REVIEW]


def test_an_allergy_that_is_not_mapped_gives_a_gap_not_silence():
    findings, gaps = run(Allergy("пыльца берёзы"), "ibuprofen")

    assert findings == []
    assert [g.kind for g in gaps] == [Kind.ALLERGY] and "пыльца" in gaps[0].reason


def test_a_proposal_that_is_not_mapped_gives_a_gap():
    unknown = Proposal(Medicine("unknown syrup", ()), 5, 2)

    findings, gaps = check_allergies(
        patient(allergic_to=[allergy_to_class("nsaid")]), unknown, KNOWLEDGE
    )

    assert findings == [] and [g.kind for g in gaps] == [Kind.ALLERGY]


def test_a_class_allergy_with_a_medicine_of_unknown_class_gives_a_gap():
    classless = Proposal(Medicine("ibuprofen", ("ibuprofen",)), 400, 3)

    findings, gaps = check_allergies(
        patient(allergic_to=[allergy_to_class("nsaid")]), classless, KNOWLEDGE
    )

    assert findings == [] and len(gaps) == 1


def test_a_patient_without_allergies_has_nothing_to_check():
    result = check_allergies(Patient(age_years=30), proposal("amoxicillin"), KNOWLEDGE)

    assert result == ([], [])


def test_every_allergy_of_the_patient_is_checked():
    allergic = patient(
        allergic_to=[allergy_to_class("nsaid"), allergy_to_class("macrolide")],
    )

    findings, _ = check_allergies(allergic, proposal("ibuprofen"), KNOWLEDGE)

    assert [f.conflicting for f in findings] == ["nsaid"]
