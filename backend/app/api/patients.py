"""Access to a patient record (FR-02, FR-03, NFR-07).

Every endpoint that works with one patient depends on `AccessiblePatient`.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app import audit
from app.api.deps import SessionDep, require_roles
from app.models import Doctor, Patient, Role, User

router = APIRouter(prefix="/patients", tags=["patients"])

# The administrator is not listed, so never reaches patient data.
ClinicalUser = Annotated[User, Depends(require_roles(Role.DOCTOR, Role.PATIENT))]


def accessible_patient(patient_id: int, user: ClinicalUser, session: SessionDep) -> Patient:
    """A patient reaches only the own record, a doctor only patients of the own clinic."""
    patient = session.get(Patient, patient_id)
    if patient is not None:
        if user.role is Role.PATIENT and patient.user_id == user.id:
            return patient
        if user.role is Role.DOCTOR:
            clinic_id = session.scalar(select(Doctor.clinic_id).where(Doctor.user_id == user.id))
            if clinic_id is not None and patient.clinic_id == clinic_id:
                return patient
    # The same answer for a missing record, so identifiers cannot be probed.
    raise HTTPException(403, "No access to this patient")


AccessiblePatient = Annotated[Patient, Depends(accessible_patient)]


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    clinic_id: int | None
    full_name: str
    birth_date: date
    sex: str
    phone: str | None


@router.get("/{patient_id}", response_model=PatientOut)
def read_patient(patient: AccessiblePatient, user: ClinicalUser, session: SessionDep) -> PatientOut:
    profile = PatientOut.model_validate(patient)
    if user.role is Role.DOCTOR:
        audit.record(session, user, "open_record", object_type="patient", object_id=patient.id)
        session.commit()
    return profile
