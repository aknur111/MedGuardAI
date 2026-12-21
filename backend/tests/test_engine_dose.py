import pytest
from engine_support import INGREDIENTS, KNOWLEDGE, patient, proposal

from app.engine.checks import check_dose
from app.engine.curated import ADULT_AGE, DOSE_LIMITS
from app.engine.types import DoseStatus, Kind, Level, Medicine, Patient, Proposal

LIMITS = {limit.ingredient: limit for limit in DOSE_LIMITS}


def run(ingredient, dose, times, age=40):
    return check_dose(patient(age=age), proposal(ingredient, dose, times), KNOWLEDGE)


def test_every_medicine_of_the_catalogue_has_a_range():
    assert set(LIMITS) == set(INGREDIENTS)


@pytest.mark.parametrize("ingredient", INGREDIENTS)
def test_the_label_maximum_is_within_range(ingredient):
    limit = LIMITS[ingredient]
    times = max(1, int(limit.max_daily_mg // limit.max_single_mg))

    findings, gaps, status = run(ingredient, limit.max_single_mg, times)

    assert (findings, gaps, status) == ([], [], DoseStatus.WITHIN_RANGE)


@pytest.mark.parametrize("ingredient", INGREDIENTS)
def test_a_single_dose_above_the_range_is_exceeded(ingredient):
    limit = LIMITS[ingredient]

    findings, gaps, status = run(ingredient, limit.max_single_mg * 1.5, 1)

    assert status == DoseStatus.EXCEEDED and gaps == []
    assert [f.level for f in findings] == [Level.REVIEW]
    assert findings[0].kind == Kind.DOSE and "single dose" in findings[0].mechanism


@pytest.mark.parametrize("ingredient", INGREDIENTS)
def test_a_daily_dose_above_the_range_is_exceeded(ingredient):
    limit = LIMITS[ingredient]
    times = int(limit.max_daily_mg // limit.max_single_mg) + 1

    findings, _, status = run(ingredient, limit.max_single_mg, times)

    assert status == DoseStatus.EXCEEDED and "daily dose" in findings[0].mechanism


def test_there_are_enough_cases_for_the_acceptance_criterion():
    assert len(INGREDIENTS) * 3 >= 30


def test_the_boundary_value_itself_is_within_range():
    assert run("paracetamol", 1000, 4)[2] == DoseStatus.WITHIN_RANGE
    assert run("paracetamol", 1000.1, 1)[2] == DoseStatus.EXCEEDED
    assert run("paracetamol", 1000, 5)[2] == DoseStatus.EXCEEDED


def test_the_alert_names_the_range_and_the_age():
    findings, _, _ = run("paracetamol", 1000, 6, age=33)

    alert = findings[0]
    assert "4000" in alert.conflicting and alert.patient_factor == "Age 33"
    assert alert.source.version


def test_a_child_gets_range_not_available_not_within_range():
    findings, gaps, status = run("paracetamol", 500, 3, age=ADULT_AGE - 1)

    assert findings == [] and status == DoseStatus.RANGE_NOT_AVAILABLE
    assert [g.kind for g in gaps] == [Kind.DOSE]


def test_an_adult_boundary_age_is_covered():
    assert run("paracetamol", 500, 3, age=ADULT_AGE)[2] == DoseStatus.WITHIN_RANGE


def test_a_medicine_without_a_range_gives_range_not_available():
    unlisted = Proposal(Medicine("valerian", ("valerian",), frozenset()), 100, 2)

    findings, gaps, status = check_dose(patient(), unlisted, KNOWLEDGE)

    assert findings == [] and status == DoseStatus.RANGE_NOT_AVAILABLE and len(gaps) == 1


def test_an_unknown_age_gives_range_not_available():
    chart = Patient(age_years=None)

    _, gaps, status = check_dose(chart, proposal("paracetamol", 500, 3), KNOWLEDGE)

    assert status == DoseStatus.RANGE_NOT_AVAILABLE and "age" in gaps[0].reason


@pytest.mark.parametrize(("dose", "times"), [(0, 1), (-5, 2), (500, 0)])
def test_a_dose_that_is_not_positive_is_not_judged(dose, times):
    _, _, status = run("paracetamol", dose, times)

    assert status == DoseStatus.RANGE_NOT_AVAILABLE


def test_a_combined_product_is_not_judged_by_one_ingredient():
    powder = Proposal(Medicine("cold powder", ("paracetamol", "phenylephrine")), 1, 3)

    _, gaps, status = check_dose(patient(), powder, KNOWLEDGE)

    assert status == DoseStatus.RANGE_NOT_AVAILABLE and "combined" in gaps[0].reason


def test_a_proposal_that_is_not_mapped_gives_range_not_available():
    unknown = Proposal(Medicine("unknown syrup", ()), 5, 2)

    _, gaps, status = check_dose(patient(), unknown, KNOWLEDGE)

    assert status == DoseStatus.RANGE_NOT_AVAILABLE and len(gaps) == 1
