"""Daily intake schedule of a regimen (FR-33). Plain Python, no database.

Hard constraints of every medicine:
- exactly the prescribed number of intakes a day;
- at least the minimum interval between two intakes, also over midnight;
- the relation to meals;
- no intake before the course starts or after it ends.

Times are minutes after midnight. The same rules check a generated schedule and a
schedule the doctor has edited.
"""

import enum
from dataclasses import dataclass
from datetime import date, timedelta


class Meal(enum.StrEnum):
    ANY = "any"
    BEFORE = "before_meal"
    WITH = "with_meal"
    AFTER = "after_meal"
    EMPTY_STOMACH = "empty_stomach"
    BEDTIME = "bedtime"


# Breakfast, lunch and dinner assumed for every patient in this version.
MEAL_TIMES = (8 * 60, 13 * 60, 19 * 60)
DAY = 24 * 60

# Substances whose own minimum interval is longer than the general rule below, in hours.
# Starting values from common label statements; to be verified by a pharmacist.
SUBSTANCE_INTERVAL_HOURS = {"paracetamol": 4, "ibuprofen": 4, "diclofenac": 4, "naproxen": 6}

# Free-text intake conditions that are understood. Anything else must be chosen by hand.
_PHRASES = {
    Meal.BEFORE: ("before_meal", "before food", "before meals", "до еды", "перед едой"),
    Meal.WITH: ("with_meal", "with food", "with meals", "во время еды"),
    Meal.AFTER: ("after_meal", "after food", "after meals", "после еды"),
    Meal.EMPTY_STOMACH: ("empty_stomach", "on an empty stomach", "натощак"),
    Meal.BEDTIME: ("bedtime", "at bedtime", "before sleep", "на ночь", "перед сном"),
    Meal.ANY: ("any", ""),
}

# Preferred times for 1, 2, 3 ... intakes a day.
_PRESETS: dict[Meal, dict[int, tuple[str, ...]]] = {
    Meal.ANY: {
        1: ("08:00",),
        2: ("08:00", "20:00"),
        3: ("08:00", "14:00", "20:00"),
        4: ("08:00", "12:00", "16:00", "20:00"),
        5: ("06:00", "10:00", "14:00", "18:00", "22:00"),
    },
    Meal.BEFORE: {1: ("07:30",), 2: ("07:30", "18:30"), 3: ("07:30", "12:30", "18:30")},
    Meal.WITH: {1: ("08:00",), 2: ("08:00", "19:00"), 3: ("08:00", "13:00", "19:00")},
    Meal.AFTER: {1: ("08:30",), 2: ("08:30", "19:30"), 3: ("08:30", "13:30", "19:30")},
    Meal.EMPTY_STOMACH: {
        1: ("07:00",),
        2: ("07:00", "22:00"),
        3: ("07:00", "16:00", "22:00"),
        4: ("07:00", "11:00", "16:00", "21:00"),
    },
    Meal.BEDTIME: {1: ("22:00",)},
}


class ScheduleError(ValueError):
    """The prescription cannot be turned into a schedule that keeps every constraint."""


@dataclass(frozen=True)
class Item:
    """One prescription of the regimen."""

    ingredient: str
    times_per_day: int
    duration_days: int
    meal: Meal = Meal.ANY


@dataclass(frozen=True)
class Plan:
    item: Item
    times: tuple[int, ...]
    start: date
    end: date
    min_interval_minutes: int


def parse_time(value: str) -> int:
    hours, _, minutes = value.partition(":")
    if not (len(hours) == 2 and len(minutes) == 2 and hours.isdigit() and minutes.isdigit()):
        raise ScheduleError(f"{value} is not a time of the form HH:MM")
    if int(hours) > 23 or int(minutes) > 59:
        raise ScheduleError(f"{value} is not a time of day")
    return int(hours) * 60 + int(minutes)


def format_time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def meal_relation(intake_condition: str | None) -> Meal | None:
    """The meal relation written in a prescription, or None if the text is not understood."""
    text = (intake_condition or "").strip().casefold()
    return next((meal for meal, phrases in _PHRASES.items() if text in phrases), None)


def minimum_interval_minutes(ingredient: str, times_per_day: int) -> int:
    """Half of an even spacing, or the substance's own interval if that is longer."""
    general = DAY // times_per_day // 2
    return max(general, SUBSTANCE_INTERVAL_HOURS.get(ingredient, 0) * 60)


def _keeps_meal_relation(minute: int, meal: Meal) -> bool:
    if meal == Meal.ANY:
        return True
    if meal == Meal.BEDTIME:
        return minute >= 21 * 60
    if meal == Meal.BEFORE:
        return any(15 <= eaten - minute <= 60 for eaten in MEAL_TIMES)
    if meal == Meal.WITH:
        return any(abs(minute - eaten) <= 15 for eaten in MEAL_TIMES)
    if meal == Meal.AFTER:
        return any(15 <= minute - eaten <= 60 for eaten in MEAL_TIMES)
    # Empty stomach: at least an hour before or two hours after every meal.
    return all(eaten - minute >= 60 or minute - eaten >= 120 for eaten in MEAL_TIMES)


def violations(item: Item, times: tuple[int, ...]) -> list[str]:
    """Every hard constraint the daily times break; empty when the schedule is valid."""
    problems = []
    if len(times) != item.times_per_day:
        problems.append(f"{item.times_per_day} intakes a day are prescribed, not {len(times)}")
    if any(not 0 <= minute < DAY for minute in times):
        return problems + ["A time is outside the day"]

    ordered = sorted(times)
    minimum = minimum_interval_minutes(item.ingredient, item.times_per_day)
    if len(ordered) > 1:
        gaps = [b - a for a, b in zip(ordered, ordered[1:], strict=False)]
        gaps.append(DAY - ordered[-1] + ordered[0])  # over midnight
        if min(gaps) < minimum:
            problems.append(
                f"Intakes of {item.ingredient} must be at least {minimum / 60:g} hours apart"
            )
    for minute in ordered:
        if not _keeps_meal_relation(minute, item.meal):
            problems.append(f"{format_time(minute)} does not fit {item.meal.value}")
    return problems


def _times_for(item: Item) -> tuple[int, ...]:
    preset = _PRESETS[item.meal].get(item.times_per_day)
    if preset is not None:
        return tuple(parse_time(value) for value in preset)
    if item.meal == Meal.ANY:  # six or more: spread over the whole day and night
        step = DAY / item.times_per_day
        return tuple(sorted((2 * 60 + round(step * n)) % DAY for n in range(item.times_per_day)))
    raise ScheduleError(
        f"{item.ingredient} cannot be taken {item.times_per_day} times a day {item.meal.value}"
    )


def plan(item: Item, start: date) -> Plan:
    if item.times_per_day < 1 or item.duration_days < 1:
        raise ScheduleError("Frequency and duration must be positive")
    times = _times_for(item)
    problems = violations(item, times)
    if problems:
        raise ScheduleError(f"{item.ingredient}: {'; '.join(problems)}")
    return Plan(
        item=item,
        times=times,
        start=start,
        end=start + timedelta(days=item.duration_days - 1),
        min_interval_minutes=minimum_interval_minutes(item.ingredient, item.times_per_day),
    )


def intakes_on(plans: list[Plan], day: date) -> list[tuple[int, str, Meal]]:
    """What the patient takes on one day, in time order. Finished courses are left out."""
    return sorted(
        (minute, p.item.ingredient, p.item.meal)
        for p in plans
        if p.start <= day <= p.end
        for minute in p.times
    )
