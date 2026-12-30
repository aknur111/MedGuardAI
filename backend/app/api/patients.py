"""Access to a patient record (FR-02, FR-03, NFR-07).

Every endpoint that works with one patient depends on `AccessiblePatient`.
"""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.api.deps import SessionDep, require_roles
from app.api.profile import ProfileIn, phone_is_taken
from app.models import (
    Alert,
    Appointment,
    AppointmentStatus,
    Decision,
    DecisionAction,
    Doctor,
    Drug,
    Patient,
    Prescription,
    Role,
    Severity,
    Slot,
    User,
)

router = APIRouter(prefix="/patients", tags=["patients"])

# The administrator is not listed, so never reaches patient data.
ClinicalUser = Annotated[User, Depends(require_roles(Role.DOCTOR, Role.PATIENT))]


def _booked_in_clinic(session: Session, patient_id: int, clinic_id: int) -> bool:
    """The patient has an active booking with a doctor of this clinic (FR-12)."""
    query = (
        select(Appointment.id)
        .join(Slot, Slot.id == Appointment.slot_id)
        .join(Doctor, Doctor.id == Slot.doctor_id)
        .where(
            Appointment.patient_id == patient_id,
            Appointment.status == AppointmentStatus.BOOKED,
            Doctor.clinic_id == clinic_id,
        )
        .limit(1)
    )
    return session.scalar(query) is not None


def accessible_patient(patient_id: int, user: ClinicalUser, session: SessionDep) -> Patient:
    """A patient reaches only the own record.

    A doctor reaches patients of the own clinic and patients who have booked there;
    cancelling the booking takes that access away again.
    """
    patient = session.get(Patient, patient_id)
    if patient is not None:
        if user.role is Role.PATIENT and patient.user_id == user.id:
            return patient
        if user.role is Role.DOCTOR:
            clinic_id = session.scalar(select(Doctor.clinic_id).where(Doctor.user_id == user.id))
            if clinic_id is not None and (
                patient.clinic_id == clinic_id or _booked_in_clinic(session, patient.id, clinic_id)
            ):
                return patient
    # The same answer for a missing record, so identifiers cannot be probed.
    raise HTTPException(403, "No access to this patient")


AccessiblePatient = Annotated[Patient, Depends(accessible_patient)]


class AcceptedRiskOut(BaseModel):
    """A risk a doctor accepted, kept visible on the card the doctor opens (FR-29)."""

    alert_id: int
    drug: str
    level: Severity
    conflicting: str
    comment: str
    doctor: str
    decided_at: datetime


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    clinic_id: int | None
    full_name: str
    birth_date: date
    sex: str
    phone: str | None
    accepted_risks: list[AcceptedRiskOut] = []


def accepted_risks(session: Session, patient_id: int) -> list[AcceptedRiskOut]:
    rows = session.execute(
        select(Decision, Alert, Drug.ingredient, Doctor.full_name)
        .join(Alert, Alert.id == Decision.alert_id)
        .join(Prescription, Prescription.id == Alert.prescription_id)
        .join(Drug, Drug.id == Prescription.drug_id)
        .join(Doctor, Doctor.id == Decision.doctor_id)
        .where(
            Prescription.patient_id == patient_id,
            Decision.action == DecisionAction.ACCEPT_RISK,
        )
        .order_by(Decision.created_at.desc(), Decision.id.desc())
    )
    return [
        AcceptedRiskOut(
            alert_id=alert.id,
            drug=ingredient,
            level=alert.severity,
            conflicting=alert.conflicting_item,
            comment=decision.comment,
            doctor=doctor,
            decided_at=decision.created_at,
        )
        for decision, alert, ingredient, doctor in rows
    ]


@router.get("/{patient_id}", response_model=PatientOut)
def read_patient(patient: AccessiblePatient, user: ClinicalUser, session: SessionDep) -> PatientOut:
    profile = PatientOut.model_validate(patient)
    if user.role is Role.DOCTOR:
        # The patient never sees the doctor's alerts, accepted or not.
        profile.accepted_risks = accepted_risks(session, patient.id)
        audit.record(session, user, "open_record", object_type="patient", object_id=patient.id)
        session.commit()
    return profile


@router.post("/{patient_id}/profile", response_model=PatientOut)
def change_profile(
    body: ProfileIn,
    patient: AccessiblePatient,
    user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    session: SessionDep,
) -> PatientOut:
    """The patient corrects the own profile; every change is journalled (FR-45)."""
    if phone_is_taken(session, body.phone, except_patient=patient.id):
        raise HTTPException(409, "This phone number belongs to another profile")
    patient.full_name = body.full_name
    patient.birth_date = body.birth_date
    patient.sex = body.sex
    patient.phone = body.phone
    audit.record(session, user, "profile_change", object_type="patient", object_id=patient.id)
    session.commit()
    return PatientOut.model_validate(patient)
