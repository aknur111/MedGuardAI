"""Connects the Drug Safety Engine to the database.

The engine itself never touches the database. This module reads the rules, the dose
ranges and the facts about one patient, and turns them into the engine's plain types.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .engine import curated
from .engine import types as t


def medicine_of(drug: m.Drug) -> t.Medicine:
    classes = frozenset({drug.drug_class}) if drug.drug_class else frozenset()
    return t.Medicine(drug.ingredient, (drug.ingredient,), classes)


def age_in_years(birth_date: date, today: date) -> int:
    had_birthday = (today.month, today.day) >= (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (0 if had_birthday else 1)


def load_knowledge(session: Session) -> t.Knowledge:
    """All active rules and every dose range, in a stable order."""
    ingredient = {drug.id: drug.ingredient for drug in session.scalars(select(m.Drug))}
    rules = tuple(
        t.Rule(
            code=row.code,
            kind=t.Kind(row.kind),
            level=t.Level(row.severity),
            mechanism=row.mechanism,
            recommendation=row.recommendation,
            source=t.Source(row.source, row.source_version, row.source_date),
            ingredient=ingredient.get(row.drug_id),
            other_ingredient=ingredient.get(row.other_drug_id),
            drug_class=row.drug_class,
            other_drug_class=row.other_drug_class,
            condition_code=row.condition_code,
        )
        for row in session.scalars(select(m.Rule).where(m.Rule.active).order_by(m.Rule.code))
    )
    limits = tuple(
        t.DoseLimit(
            ingredient=ingredient[row.drug_id],
            min_age_years=row.min_age_years,
            max_age_years=row.max_age_years,
            max_single_mg=row.max_single_mg,
            max_daily_mg=row.max_daily_mg,
            source=t.Source(row.source, row.source_version, row.source_date),
        )
        for row in session.scalars(select(m.DoseLimit).order_by(m.DoseLimit.id))
    )
    return t.Knowledge(rules=rules, dose_limits=limits)


def patient_facts(session: Session, patient_id: int, today: date) -> t.Patient:
    """Active medicines, allergies and diagnoses of a patient (rejected entries are ignored)."""
    patient = session.get(m.Patient, patient_id)
    entries = session.scalars(
        select(m.HistoryEntry)
        .where(
            m.HistoryEntry.patient_id == patient_id,
            m.HistoryEntry.status == m.EntryStatus.ACTIVE,
        )
        .order_by(m.HistoryEntry.id)
    )
    medicines, allergies, conditions = [], [], []
    for entry in entries:
        drug = session.get(m.Drug, entry.drug_id) if entry.drug_id else None
        if entry.kind == m.EntryKind.MEDICATION:
            medicines.append(medicine_of(drug) if drug else t.Medicine(entry.title, ()))
        elif entry.kind == m.EntryKind.ALLERGY:
            allergies.append(
                t.Allergy(
                    label=entry.title,
                    ingredient=drug.ingredient if drug else None,
                    drug_class=drug.drug_class if drug else None,
                )
            )
        elif entry.kind == m.EntryKind.CONDITION:
            conditions.append(t.Condition(entry.title, entry.code))
    return t.Patient(
        age_years=age_in_years(patient.birth_date, today),
        medicines=tuple(medicines),
        allergies=tuple(allergies),
        conditions=tuple(conditions),
    )


def seed_curated(session: Session) -> tuple[int, int]:
    """Insert the curated starter rules and ranges. Existing rule codes are kept as they are.

    Returns the number of rules and dose ranges added. Every ingredient must exist in the
    drugs table, otherwise the call fails rather than loading a rule that never applies.
    """
    drug_id = {drug.ingredient: drug.id for drug in session.scalars(select(m.Drug))}
    existing = set(session.scalars(select(m.Rule.code)))
    added_rules = 0
    for rule in curated.RULES:
        if rule.code in existing:
            continue
        session.add(
            m.Rule(
                code=rule.code,
                kind=m.RuleKind(rule.kind),
                severity=m.Severity(rule.level),
                drug_id=drug_id[rule.ingredient] if rule.ingredient else None,
                other_drug_id=drug_id[rule.other_ingredient] if rule.other_ingredient else None,
                drug_class=rule.drug_class,
                other_drug_class=rule.other_drug_class,
                condition_code=rule.condition_code,
                mechanism=rule.mechanism,
                recommendation=rule.recommendation,
                source=rule.source.name,
                source_version=rule.source.version,
                source_date=rule.source.date,
            )
        )
        added_rules += 1

    added_limits = 0
    if not session.scalar(select(m.DoseLimit.id).limit(1)):
        for limit in curated.DOSE_LIMITS:
            session.add(
                m.DoseLimit(
                    drug_id=drug_id[limit.ingredient],
                    min_age_years=limit.min_age_years,
                    max_age_years=limit.max_age_years,
                    max_single_mg=limit.max_single_mg,
                    max_daily_mg=limit.max_daily_mg,
                    source=limit.source.name,
                    source_version=limit.source.version,
                    source_date=limit.source.date,
                )
            )
            added_limits += 1
    return added_rules, added_limits
