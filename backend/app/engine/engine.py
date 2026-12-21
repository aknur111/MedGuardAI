"""Runs the five checks and assembles one result (FR-22 to FR-27, NFR-04)."""

from .checks import (
    check_allergies,
    check_contraindications,
    check_dose,
    check_duplication,
    check_interactions,
)
from .types import Finding, Gap, Kind, Knowledge, Level, Patient, Proposal, Result, Summary

_LEVEL_ORDER = {level: position for position, level in enumerate(Level)}
_KIND_ORDER = {kind: position for position, kind in enumerate(Kind)}


def _sort_key(finding: Finding):
    return (
        _LEVEL_ORDER[finding.level],
        _KIND_ORDER[finding.kind],
        finding.rule_code,
        finding.conflicting,
    )


def run_checks(patient: Patient, proposal: Proposal, knowledge: Knowledge) -> Result:
    """Check the proposal against the patient.

    The result is a pure function of its inputs: the same facts and rules always give the
    same alerts in the same order. No language model takes part (NFR-03).
    """
    findings: list[Finding] = []
    gaps: list[Gap] = []
    # An empty knowledge base would otherwise look like "nothing found" (NFR-04).
    for kind in (Kind.INTERACTION, Kind.CONTRAINDICATION):
        if not any(rule.kind == kind for rule in knowledge.rules):
            gaps.append(Gap(kind, f"No {kind.value} rules are loaded"))
    for check in (check_interactions, check_allergies, check_contraindications, check_duplication):
        found, missing = check(patient, proposal, knowledge)
        findings += found
        gaps += missing
    found, missing, dose_status = check_dose(patient, proposal, knowledge)
    findings += found
    gaps += missing

    ordered = tuple(sorted(findings, key=_sort_key))
    unique_gaps = tuple(dict.fromkeys(gaps))
    if ordered:
        summary = Summary.ALERTS
    elif unique_gaps:
        summary = Summary.INSUFFICIENT_DATA
    else:
        summary = Summary.NO_FINDINGS
    return Result(findings=ordered, gaps=unique_gaps, dose_status=dose_status, summary=summary)
