"""The five checks of the Drug Safety Engine (FR-22 to FR-26).

Each check returns its findings and the gaps it could not close. A check never
reports "no risk" by itself: missing data become a gap (NFR-04).
"""

from datetime import date

from .types import (
    DoseStatus,
    Finding,
    Gap,
    Kind,
    Knowledge,
    Level,
    Patient,
    Proposal,
    Rule,
    Source,
)

Outcome = tuple[list[Finding], list[Gap]]

# Same substance and same class are decided from the drug table itself, not from a rule,
# so a missing rule can never hide them.
DRUG_TABLE = Source("MedGuard drug table", "0.1", date(2026, 12, 2))


def _finding(rule: Rule, proposed: str, conflicting: str, patient_factor: str) -> Finding:
    return Finding(
        kind=rule.kind,
        level=rule.level,
        rule_code=rule.code,
        proposed=proposed,
        conflicting=conflicting,
        patient_factor=patient_factor,
        mechanism=rule.mechanism,
        recommendation=rule.recommendation,
        source=rule.source,
    )


def _rules(knowledge: Knowledge, kind: Kind) -> list[Rule]:
    return [rule for rule in knowledge.rules if rule.kind == kind]


def check_interactions(patient: Patient, proposal: Proposal, knowledge: Knowledge) -> Outcome:
    """FR-22: the proposed medicine against every active medicine of the patient."""
    findings: list[Finding] = []
    gaps: list[Gap] = []
    if not proposal.medicine.is_mapped:
        gaps.append(
            Gap(Kind.INTERACTION, f"{proposal.medicine.name} is not mapped to an active substance")
        )
        return findings, gaps

    rules = _rules(knowledge, Kind.INTERACTION)
    for taken in patient.medicines:
        if not taken.is_mapped:
            gaps.append(Gap(Kind.INTERACTION, f"{taken.name} is not mapped to an active substance"))
            continue
        seen: set[str] = set()
        for rule in rules:
            pair = {rule.ingredient, rule.other_ingredient}
            matched = any(
                {a, b} == pair
                for a in proposal.medicine.ingredients
                for b in taken.ingredients
                if a != b
            )
            if matched and rule.code not in seen:
                seen.add(rule.code)
                findings.append(
                    _finding(
                        rule,
                        proposal.medicine.name,
                        taken.name,
                        f"The patient takes {taken.name}",
                    )
                )
    return findings, gaps


def check_allergies(patient: Patient, proposal: Proposal, knowledge: Knowledge) -> Outcome:
    """FR-23: allergies of the patient, including cross-reactivity within the class."""
    findings: list[Finding] = []
    gaps: list[Gap] = []
    medicine = proposal.medicine
    if not medicine.is_mapped:
        gaps.append(Gap(Kind.ALLERGY, f"{medicine.name} is not mapped to an active substance"))
        return findings, gaps

    cross_rules = _rules(knowledge, Kind.ALLERGY)
    for allergy in patient.allergies:
        factor = f"Allergy to {allergy.label}"
        if allergy.ingredient is None and allergy.drug_class is None:
            gaps.append(Gap(Kind.ALLERGY, f"The allergy to {allergy.label} is not mapped"))
            continue

        if allergy.ingredient in medicine.ingredients:
            findings.append(
                Finding(
                    kind=Kind.ALLERGY,
                    level=Level.CRITICAL,
                    rule_code="ALG-SUBSTANCE",
                    proposed=medicine.name,
                    conflicting=allergy.label,
                    patient_factor=factor,
                    mechanism="The patient is allergic to this active substance.",
                    recommendation="Do not prescribe; choose a medicine of another class.",
                    source=DRUG_TABLE,
                )
            )
        elif allergy.drug_class is not None and allergy.drug_class in medicine.classes:
            findings.append(
                Finding(
                    kind=Kind.ALLERGY,
                    level=Level.CRITICAL,
                    rule_code="ALG-CLASS",
                    proposed=medicine.name,
                    conflicting=allergy.label,
                    patient_factor=factor,
                    mechanism=(
                        f"Medicines of the class {allergy.drug_class} share allergic reactions "
                        "(cross-reactivity)."
                    ),
                    recommendation="Do not prescribe; choose a medicine of another class.",
                    source=DRUG_TABLE,
                )
            )
        elif allergy.drug_class is not None and not medicine.classes:
            gaps.append(Gap(Kind.ALLERGY, f"The class of {medicine.name} is not known"))

        for rule in cross_rules:
            if (
                allergy.drug_class is not None
                and rule.drug_class == allergy.drug_class
                and rule.other_drug_class in medicine.classes
                and not any(f.rule_code == rule.code for f in findings)
                and allergy.drug_class not in medicine.classes
            ):
                findings.append(_finding(rule, medicine.name, allergy.label, factor))
    return findings, gaps


def _condition_matches(patient_code: str, rule_code: str) -> bool:
    """A rule for K29 covers K29.5; a rule for I10 does not cover I100."""
    patient_code, rule_code = patient_code.strip().upper(), rule_code.strip().upper()
    return patient_code == rule_code or patient_code.startswith(rule_code + ".")


def check_contraindications(patient: Patient, proposal: Proposal, knowledge: Knowledge) -> Outcome:
    """FR-24: the proposed medicine against the active diagnoses of the patient."""
    findings: list[Finding] = []
    gaps: list[Gap] = []
    medicine = proposal.medicine
    if not medicine.is_mapped:
        gaps.append(
            Gap(Kind.CONTRAINDICATION, f"{medicine.name} is not mapped to an active substance")
        )
        return findings, gaps

    rules = _rules(knowledge, Kind.CONTRAINDICATION)
    for condition in patient.conditions:
        if not condition.code:
            gaps.append(
                Gap(Kind.CONTRAINDICATION, f"The diagnosis {condition.label} has no ICD-10 code")
            )
            continue
        # When a category rule (N18) and a narrower one (N18.4) both match the same
        # substance or class, only the narrower one speaks: it carries the right level.
        best: dict[tuple[str | None, str | None], Rule] = {}
        for rule in rules:
            applies = rule.ingredient in medicine.ingredients or rule.drug_class in medicine.classes
            if (
                applies
                and rule.condition_code
                and _condition_matches(condition.code, rule.condition_code)
            ):
                target = (rule.ingredient, rule.drug_class)
                current = best.get(target)
                if current is None or len(rule.condition_code) > len(current.condition_code):
                    best[target] = rule
        for rule in best.values():
            findings.append(
                _finding(
                    rule,
                    medicine.name,
                    condition.label,
                    f"Diagnosis {condition.label} ({condition.code})",
                )
            )
    return findings, gaps


def check_duplication(patient: Patient, proposal: Proposal, knowledge: Knowledge) -> Outcome:
    """FR-25: the same substance under another name, or two medicines of one class."""
    findings: list[Finding] = []
    gaps: list[Gap] = []
    medicine = proposal.medicine
    if not medicine.is_mapped:
        gaps.append(Gap(Kind.DUPLICATION, f"{medicine.name} is not mapped to an active substance"))
        return findings, gaps

    for taken in patient.medicines:
        if not taken.is_mapped:
            gaps.append(Gap(Kind.DUPLICATION, f"{taken.name} is not mapped to an active substance"))
            continue
        shared = sorted(set(medicine.ingredients) & set(taken.ingredients))
        if shared:
            findings.append(
                Finding(
                    kind=Kind.DUPLICATION,
                    level=Level.CRITICAL,
                    rule_code="DUP-SUBSTANCE",
                    proposed=medicine.name,
                    conflicting=taken.name,
                    patient_factor=f"The patient already takes {taken.name}",
                    mechanism=(
                        f"Both medicines contain {', '.join(shared)}, so the doses add up "
                        "and can exceed the safe daily amount."
                    ),
                    recommendation="Do not add a second medicine with the same substance.",
                    source=DRUG_TABLE,
                )
            )
            continue
        common = sorted(medicine.classes & taken.classes)
        if common:
            findings.append(
                Finding(
                    kind=Kind.DUPLICATION,
                    level=Level.REVIEW,
                    rule_code="DUP-CLASS",
                    proposed=medicine.name,
                    conflicting=taken.name,
                    patient_factor=f"The patient already takes {taken.name}",
                    mechanism=(
                        f"Both medicines belong to the class {', '.join(common)}; "
                        "taking two of one class adds side effects without more benefit."
                    ),
                    recommendation="Keep one medicine of the class or justify taking both.",
                    source=DRUG_TABLE,
                )
            )
        elif not medicine.classes or not taken.classes:
            gaps.append(
                Gap(Kind.DUPLICATION, f"The class of {taken.name} or the proposal is not known")
            )
    return findings, gaps


def _no_range(reason: str) -> tuple[list[Finding], list[Gap], DoseStatus]:
    return [], [Gap(Kind.DOSE, reason)], DoseStatus.RANGE_NOT_AVAILABLE


def check_dose(
    patient: Patient, proposal: Proposal, knowledge: Knowledge
) -> tuple[list[Finding], list[Gap], DoseStatus]:
    """FR-26: single and daily dose against the label range for the patient's age."""
    medicine = proposal.medicine
    if not medicine.is_mapped:
        return _no_range(f"{medicine.name} is not mapped to an active substance")
    if len(medicine.ingredients) > 1:
        return _no_range(f"The dose of the combined product {medicine.name} is not checked")
    if proposal.dose_mg <= 0 or proposal.times_per_day <= 0:
        return _no_range("The dose or the frequency is not a positive number")
    if patient.age_years is None:
        return _no_range("The age of the patient is not known")

    age = patient.age_years
    limit = next(
        (
            item
            for item in knowledge.dose_limits
            if item.ingredient == medicine.ingredients[0]
            and item.min_age_years <= age
            and (item.max_age_years is None or age <= item.max_age_years)
        ),
        None,
    )
    if limit is None:
        return _no_range(f"The range for {medicine.name} at age {age} is not available")

    daily = proposal.dose_mg * proposal.times_per_day
    problems = []
    if proposal.dose_mg > limit.max_single_mg:
        problems.append(f"single dose {proposal.dose_mg:g} mg above {limit.max_single_mg:g} mg")
    if daily > limit.max_daily_mg:
        problems.append(f"daily dose {daily:g} mg above {limit.max_daily_mg:g} mg")
    if not problems:
        return [], [], DoseStatus.WITHIN_RANGE

    finding = Finding(
        kind=Kind.DOSE,
        level=Level.REVIEW,
        rule_code="DOSE-RANGE",
        proposed=medicine.name,
        conflicting=(
            f"label range {limit.max_single_mg:g} mg per dose, {limit.max_daily_mg:g} mg per day"
        ),
        patient_factor=f"Age {age}",
        mechanism="The proposed dose exceeds the label range: " + "; ".join(problems) + ".",
        recommendation="Reduce the dose or the frequency to the label range.",
        source=limit.source,
    )
    return [finding], [], DoseStatus.EXCEEDED
