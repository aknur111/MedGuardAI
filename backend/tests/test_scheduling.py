"""FR-33: the hard constraints hold for 30 test regimens.

The constraints are checked here again from their definition, not with the generator's
own validator.
"""

from datetime import date, timedelta

import pytest

from app.scheduling import (
    Item,
    Meal,
    ScheduleError,
    format_time,
    intakes_on,
    meal_relation,
    minimum_interval_minutes,
    parse_time,
    plan,
    violations,
)

START = date(2027, 1, 11)
A, B, W, F, E, N = Meal.ANY, Meal.BEFORE, Meal.WITH, Meal.AFTER, Meal.EMPTY_STOMACH, Meal.BEDTIME

# (ingredient, intakes a day, days, meal relation)
REGIMENS = [
    [("paracetamol", 1, 3, A)],
    [("paracetamol", 3, 5, F)],
    [("paracetamol", 4, 3, A)],
    [("paracetamol", 5, 2, A)],
    [("paracetamol", 6, 2, A)],
    [("ibuprofen", 3, 5, F)],
    [("ibuprofen", 4, 3, E)],
    [("naproxen", 2, 7, F)],
    [("naproxen", 3, 5, A)],
    [("diclofenac", 3, 5, W)],
    [("amoxicillin", 3, 7, A)],
    [("amoxicillin", 2, 10, F)],
    [("azithromycin", 1, 3, E)],
    [("clarithromycin", 2, 14, A)],
    [("ciprofloxacin", 2, 7, E)],
    [("omeprazole", 1, 28, B)],
    [("levothyroxine", 1, 90, E)],
    [("atorvastatin", 1, 30, N)],
    [("simvastatin", 1, 30, N)],
    [("metformin", 3, 30, W)],
    [("metformin", 2, 30, B)],
    [("warfarin", 1, 30, A)],
    [("cefuroxime", 2, 7, F), ("omeprazole", 1, 7, B)],
    [("amoxicillin", 3, 5, F), ("paracetamol", 4, 3, A)],
    [("levothyroxine", 1, 60, E), ("metformin", 2, 60, W), ("atorvastatin", 1, 60, N)],
    [("lisinopril", 1, 30, A), ("spironolactone", 1, 30, F)],
    [("sertraline", 1, 28, F), ("cetirizine", 1, 10, N)],
    [("carbamazepine", 3, 30, W), ("omeprazole", 2, 14, B)],
    [("salbutamol", 4, 5, A), ("ibuprofen", 3, 3, W), ("amoxicillin", 3, 7, E)],
    [("apixaban", 2, 30, A), ("valsartan", 1, 30, B), ("cetirizine", 1, 1, A)],
]


def minutes_apart(times):
    ordered = sorted(times)
    gaps = [b - a for a, b in zip(ordered, ordered[1:], strict=False)]
    return min(gaps + [24 * 60 - ordered[-1] + ordered[0]]) if len(ordered) > 1 else 24 * 60


def relation_holds(minute, meal):
    meals = (480, 780, 1140)
    return {
        A: lambda: True,
        N: lambda: minute >= 1260,
        B: lambda: any(0 < eaten - minute <= 60 for eaten in meals),
        W: lambda: any(abs(eaten - minute) <= 15 for eaten in meals),
        F: lambda: any(0 < minute - eaten <= 60 for eaten in meals),
        E: lambda: not any(eaten - 60 < minute < eaten + 120 for eaten in meals),
    }[meal]()


def test_there_are_30_regimens():
    assert len(REGIMENS) == 30


@pytest.mark.parametrize("regimen", REGIMENS, ids=lambda r: "+".join(f"{m[0]}x{m[1]}" for m in r))
def test_every_hard_constraint_holds(regimen):
    plans = [plan(Item(*medicine), START) for medicine in regimen]

    for (ingredient, per_day, days, meal), made in zip(regimen, plans, strict=True):
        assert len(made.times) == len(set(made.times)) == per_day
        assert all(0 <= minute < 24 * 60 for minute in made.times)
        assert minutes_apart(made.times) >= minimum_interval_minutes(ingredient, per_day)
        assert all(relation_holds(minute, meal) for minute in made.times)
        assert (made.start, made.end) == (START, START + timedelta(days=days - 1))

    longest = max(days for _, _, days, _ in regimen)
    for offset in range(-1, longest + 1):
        day = START + timedelta(days=offset)
        taken = intakes_on(plans, day)
        assert taken == sorted(taken)
        expected = sum(per_day for _, per_day, days, _ in regimen if 0 <= offset < days)
        assert len(taken) == expected  # nothing before the start or after the course ends


def test_the_substance_interval_wins_when_it_is_longer():
    assert minimum_interval_minutes("paracetamol", 4) == 4 * 60
    assert minimum_interval_minutes("amoxicillin", 4) == 3 * 60
    assert minimum_interval_minutes("amoxicillin", 2) == 6 * 60


@pytest.mark.parametrize(
    "item",
    [
        Item("paracetamol", 7, 3),  # 4 hours apart does not fit 7 times
        Item("naproxen", 3, 3, F),  # meals are 5 hours apart, naproxen needs 6
        Item("amoxicillin", 4, 3, W),  # only three meals
        Item("atorvastatin", 2, 3, N),  # one bedtime a day
        Item("amoxicillin", 0, 3),
        Item("amoxicillin", 1, 0),
    ],
)
def test_a_prescription_that_cannot_keep_the_constraints_is_refused(item):
    with pytest.raises(ScheduleError):
        plan(item, START)


@pytest.mark.parametrize(
    ("times", "meal", "words"),
    [
        (("08:00",), A, "2 intakes"),
        (("08:00", "09:00"), A, "hours apart"),
        (("23:00", "01:00"), A, "hours apart"),
        (("10:00", "20:00"), W, "does not fit"),
        (("08:00", "20:00"), E, "does not fit"),
    ],
)
def test_edited_times_are_checked_with_the_same_rules(times, meal, words):
    item = Item("amoxicillin", 2, 5, meal)

    problems = violations(item, tuple(parse_time(t) for t in times))

    assert any(words in problem for problem in problems)


@pytest.mark.parametrize("value", ["8:00", "24:00", "12:60", "noon", "", "12-00"])
def test_a_bad_time_is_refused(value):
    with pytest.raises(ScheduleError):
        parse_time(value)


def test_times_are_written_and_read_back():
    assert format_time(parse_time("07:05")) == "07:05"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("after food", F),
        ("После еды", F),
        ("до еды", B),
        ("натощак", E),
        ("на ночь", N),
        ("with_meal", W),
        (None, A),
        ("  ", A),
        ("with grapefruit juice", None),
    ],
)
def test_the_intake_condition_is_read_or_left_to_the_doctor(text, expected):
    assert meal_relation(text) == expected
