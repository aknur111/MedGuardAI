"""The five checks of the Drug Safety Engine (FR-22 to FR-26).

Each check returns its findings and the gaps it could not close. A check never
reports "no risk" by itself: missing data become a gap (NFR-04).
"""

from .types import Finding, Gap, Kind, Knowledge, Patient, Proposal, Rule

Outcome = tuple[list[Finding], list[Gap]]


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
