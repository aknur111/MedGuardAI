"""Proposing a medicine and deciding about its alerts (FR-21, FR-27 to FR-29, FR-45).

Saving a proposal runs the safety check at once. The doctor then answers each alert.
"""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.deps import SessionDep, require_roles
from app.api.patients import AccessiblePatient, accessible_patient
from app.config import get_settings
from app.engine.engine import run_checks
from app.engine.types import Finding, Proposal
from app.models import (
    Alert,
    AlertExplanation,
    Decision,
    DecisionAction,
    Doctor,
    Drug,
    Prescription,
    Role,
    Rule,
    RuleKind,
    Severity,
    User,
    Visit,
)
from app.safety_data import load_knowledge, medicine_of, patient_facts

router = APIRouter(tags=["safety check"])

DoctorUser = Annotated[User, Depends(require_roles(Role.DOCTOR))]


class ProposalIn(BaseModel):
    drug_id: int
    dose_mg: float = Field(gt=0, le=100_000)
    times_per_day: int = Field(ge=1, le=24)
    duration_days: int = Field(ge=1, le=365)
    intake_condition: str | None = Field(default=None, max_length=100)
    visit_id: int | None = None


class SourceOut(BaseModel):
    name: str
    version: str
    date: date


class DecisionOut(BaseModel):
    id: int
    alert_id: int
    doctor_id: int
    action: DecisionAction
    comment: str | None
    created_at: datetime


class AlertOut(BaseModel):
    """The six elements of FR-28, plus the rule code and the decision, if any."""

    id: int
    level: Severity
    kind: RuleKind
    proposed: str
    conflicting: str
    mechanism: str
    patient_factor: str
    recommendation: str
    source: SourceOut
    rule_code: str
    # FR-27: informational findings start collapsed, critical ones never hide.
    collapsed_by_default: bool
    decision: DecisionOut | None
    # The stored explanation (FR-32), if one was made: POST /alerts/{id}/explanation.
    explanation: str | None = None
    explanation_mode: str | None = None


class PrescriptionOut(BaseModel):
    id: int
    patient_id: int
    drug_id: int
    drug: str
    dose_mg: float
    times_per_day: int
    duration_days: int
    intake_condition: str | None
    summary: str | None
    dose_status: str | None
    gaps: list[str]
    open_critical: int
    alerts: list[AlertOut]
    created_at: datetime


def _decision_out(decision: Decision) -> DecisionOut:
    return DecisionOut(
        id=decision.id,
        alert_id=decision.alert_id,
        doctor_id=decision.doctor_id,
        action=decision.action,
        comment=decision.comment,
        created_at=decision.created_at,
    )


def _prescription_out(session: Session, prescription: Prescription) -> PrescriptionOut:
    drug = session.get(Drug, prescription.drug_id)
    alerts = session.scalars(
        select(Alert).where(Alert.prescription_id == prescription.id).order_by(Alert.id)
    ).all()
    decisions = {
        decision.alert_id: decision
        for decision in session.scalars(
            select(Decision).where(Decision.alert_id.in_([a.id for a in alerts]))
        )
    }
    # Stored explanations are shown only while generation is on (MED-33, FR-32).
    explanations = (
        {
            row.alert_id: row
            for row in session.scalars(
                select(AlertExplanation).where(
                    AlertExplanation.alert_id.in_([a.id for a in alerts])
                )
            )
        }
        if get_settings().generated_explanations
        else {}
    )
    items = [
        AlertOut(
            id=alert.id,
            level=alert.severity,
            kind=alert.kind,
            proposed=drug.ingredient,
            conflicting=alert.conflicting_item,
            mechanism=alert.mechanism,
            patient_factor=alert.patient_factor,
            recommendation=alert.recommendation,
            source=SourceOut(
                name=alert.source, version=alert.source_version, date=alert.source_date
            ),
            rule_code=alert.rule_code,
            collapsed_by_default=alert.severity == Severity.INFORMATIONAL,
            decision=_decision_out(decisions[alert.id]) if alert.id in decisions else None,
            explanation=explanations[alert.id].text if alert.id in explanations else None,
            explanation_mode=explanations[alert.id].mode if alert.id in explanations else None,
        )
        for alert in alerts
    ]
    return PrescriptionOut(
        id=prescription.id,
        patient_id=prescription.patient_id,
        drug_id=prescription.drug_id,
        drug=drug.ingredient,
        dose_mg=prescription.dose_mg,
        times_per_day=prescription.times_per_day,
        duration_days=prescription.duration_days,
        intake_condition=prescription.intake_condition,
        summary=prescription.check_summary,
        dose_status=prescription.dose_status,
        gaps=prescription.check_gaps or [],
        open_critical=sum(1 for a in items if a.level == Severity.CRITICAL and a.decision is None),
        alerts=items,
        created_at=prescription.created_at,
    )


def alert_row(prescription_id: int, finding: Finding, rule_id: int | None) -> Alert:
    return Alert(
        prescription_id=prescription_id,
        rule_id=rule_id,
        kind=RuleKind(finding.kind),
        severity=Severity(finding.level),
        patient_factor=finding.patient_factor[:300],
        message=f"{finding.proposed} and {finding.conflicting}: {finding.mechanism}"[:1000],
        rule_code=finding.rule_code,
        conflicting_item=finding.conflicting[:300],
        mechanism=finding.mechanism,
        recommendation=finding.recommendation,
        source=finding.source.name,
        source_version=finding.source.version,
        source_date=finding.source.date,
    )


@router.post(
    "/patients/{patient_id}/prescriptions", response_model=PrescriptionOut, status_code=201
)
def propose_medicine(
    body: ProposalIn, patient: AccessiblePatient, user: DoctorUser, session: SessionDep
) -> PrescriptionOut:
    """Store the proposal and run the safety check on it straight away (FR-21)."""
    doctor = session.scalar(select(Doctor).where(Doctor.user_id == user.id))
    drug = session.get(Drug, body.drug_id)
    if drug is None:
        raise HTTPException(422, "Unknown medicine")
    if body.visit_id is not None:
        visit = session.get(Visit, body.visit_id)
        if visit is None or visit.patient_id != patient.id or visit.doctor_id != doctor.id:
            raise HTTPException(422, "The visit does not belong to this doctor and patient")

    result = run_checks(
        patient_facts(session, patient.id, date.today()),
        Proposal(medicine_of(drug), body.dose_mg, body.times_per_day),
        load_knowledge(session),
    )

    prescription = Prescription(
        patient_id=patient.id,
        doctor_id=doctor.id,
        visit_id=body.visit_id,
        drug_id=drug.id,
        dose_mg=body.dose_mg,
        times_per_day=body.times_per_day,
        duration_days=body.duration_days,
        intake_condition=body.intake_condition,
        check_summary=result.summary.value,
        dose_status=result.dose_status.value,
        check_gaps=[gap.reason for gap in result.gaps],
    )
    session.add(prescription)
    session.flush()
    rule_ids = dict(
        session.execute(
            select(Rule.code, Rule.id).where(Rule.code.in_([f.rule_code for f in result.findings]))
        ).all()
    )
    session.add_all(
        alert_row(prescription.id, finding, rule_ids.get(finding.rule_code))
        for finding in result.findings
    )
    audit.record(
        session, user, "safety_check", object_type="prescription", object_id=prescription.id
    )
    session.commit()
    return _prescription_out(session, prescription)


@router.get("/prescriptions/{prescription_id}", response_model=PrescriptionOut)
def read_prescription(
    prescription_id: int, user: DoctorUser, session: SessionDep
) -> PrescriptionOut:
    """For doctors only: the reply is the safety check, which a patient never sees.

    A patient sees medicines through the approved schedule (FR-35).
    """
    prescription = session.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(403, "No access to this prescription")  # same answer as no access
    accessible_patient(prescription.patient_id, user, session)
    return _prescription_out(session, prescription)


class DecisionIn(BaseModel):
    action: DecisionAction
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def accepting_a_risk_needs_a_comment(self) -> "DecisionIn":
        """FR-29: a risk is accepted only with a written reason."""
        if self.comment is not None:
            self.comment = self.comment.strip() or None
        if self.action == DecisionAction.ACCEPT_RISK and not self.comment:
            raise ValueError("A comment is required to accept a risk")
        return self


_JOURNAL_ACTION = {
    DecisionAction.ACCEPT_RISK: "accept_risk",
    DecisionAction.CHANGE: "change_after_alert",
    DecisionAction.CANCEL: "cancel_after_alert",
}


@router.post("/alerts/{alert_id}/decision", response_model=DecisionOut, status_code=201)
def decide(alert_id: int, body: DecisionIn, user: DoctorUser, session: SessionDep) -> DecisionOut:
    """The prescribing doctor answers an alert: accept the risk, change or cancel."""
    alert = session.get(Alert, alert_id)
    prescription = session.get(Prescription, alert.prescription_id) if alert else None
    doctor = session.scalar(select(Doctor).where(Doctor.user_id == user.id))
    if prescription is None or prescription.doctor_id != doctor.id:
        raise HTTPException(403, "No access to this alert")  # also the answer for a missing alert
    accessible_patient(prescription.patient_id, user, session)
    if session.scalar(select(Decision.id).where(Decision.alert_id == alert.id)) is not None:
        raise HTTPException(409, "This alert already has a decision")

    decision = Decision(
        alert_id=alert.id, doctor_id=doctor.id, action=body.action, comment=body.comment
    )
    session.add(decision)
    audit.record(
        session, user, _JOURNAL_ACTION[body.action], object_type="alert", object_id=alert.id
    )
    try:
        session.commit()
    except IntegrityError as error:
        # A parallel request answered the same alert first; the database allows one decision.
        session.rollback()
        raise HTTPException(409, "This alert already has a decision") from error
    session.refresh(decision)
    return _decision_out(decision)
