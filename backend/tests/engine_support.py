"""Helpers for the engine tests. They need no database."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data"))

import catalog  # noqa: E402

from app.engine import curated  # noqa: E402
from app.engine.types import (  # noqa: E402
    Allergy,
    Condition,
    Knowledge,
    Medicine,
    Patient,
    Proposal,
)

INGREDIENTS = list(catalog.DRUGS)
CLASSES = sorted({cls for cls, _ in catalog.DRUGS.values()})
KNOWLEDGE = Knowledge(rules=curated.RULES, dose_limits=curated.DOSE_LIMITS)


def medicine(ingredient: str) -> Medicine:
    drug_class = catalog.DRUGS[ingredient][0]
    return Medicine(ingredient, (ingredient,), frozenset({drug_class}))


def drug_class(ingredient: str) -> str:
    return catalog.DRUGS[ingredient][0]


def members(drug_class_name: str) -> list[str]:
    return [name for name, (cls, _) in catalog.DRUGS.items() if cls == drug_class_name]


def patient(
    *,
    takes=(),
    allergic_to=(),
    conditions=(),
    age=40,
) -> Patient:
    return Patient(
        age_years=age,
        medicines=tuple(medicine(name) for name in takes),
        allergies=tuple(allergic_to),
        conditions=tuple(Condition(code, code) for code in conditions),
    )


def proposal(ingredient: str, dose_mg: float = 10, times_per_day: int = 1) -> Proposal:
    return Proposal(medicine(ingredient), dose_mg, times_per_day)


def allergy_to_substance(ingredient: str) -> Allergy:
    return Allergy(ingredient, ingredient=ingredient, drug_class=drug_class(ingredient))


def allergy_to_class(class_name: str) -> Allergy:
    return Allergy(class_name, drug_class=class_name)
