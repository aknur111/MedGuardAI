"""What the administrator may see and do (UC-22 to UC-26, FR-39, FR-40, FR-44).

Nothing here returns patient names, contacts or clinical data (FR-02). Counts are
numbers only, and the doctor list carries the fields of FR-40 and nothing else.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.api.deps import SessionDep, require_roles
from app.models import (
    Appointment,
    AppointmentStatus,
    AuditEvent,
    Clinic,
    Doctor,
    Patient,
    Role,
    Slot,
    User,
)

router = APIRouter(prefix="/admin", tags=["administrator"])

AdminUser = Annotated[User, Depends(require_roles(Role.ADMINISTRATOR))]

RECENT = timedelta(days=30)


def clinic_users(clinic_id: int):
    """User ids of a clinic: its doctors, and patients registered or booked there."""
    doctors = select(Doctor.user_id).where(Doctor.clinic_id == clinic_id)
    booked = (
        select(Appointment.patient_id)
        .join(Slot, Slot.id == Appointment.slot_id)
        .join(Doctor, Doctor.id == Slot.doctor_id)
        .where(Doctor.clinic_id == clinic_id, Appointment.status == AppointmentStatus.BOOKED)
    )
    patients = select(Patient.user_id).where(
        Patient.user_id.is_not(None),
        or_(Patient.clinic_id == clinic_id, Patient.id.in_(booked)),
    )
    return doctors.union(patients)


class ClinicCounts(BaseModel):
    clinic_id: int
    name: str
    city: str
    doctors: int
    # Enabled accounts of the clinic, and those of them that signed in within 30 days.
    active_users: int
    signed_in_30_days: int


class StatisticsOut(BaseModel):
    clinics_total: int
    clinics: list[ClinicCounts]


class DoctorAccountOut(BaseModel):
    doctor_id: int
    name: str
    specialty: str
    active: bool


class ClinicDoctorsOut(BaseModel):
    clinic_id: int
    name: str
    city: str
    doctors: list[DoctorAccountOut]


class ActivationIn(BaseModel):
    active: bool


def _clinics(session: Session) -> list[Clinic]:
    return list(session.scalars(select(Clinic).order_by(Clinic.id)))


def _count(session: Session, query) -> int:
    return session.scalar(select(func.count()).select_from(query.subquery()))


@router.get("/statistics", response_model=StatisticsOut)
def statistics(user: AdminUser, session: SessionDep) -> StatisticsOut:
    since = datetime.now(UTC) - RECENT
    signed_in = select(AuditEvent.user_id).where(
        AuditEvent.action == "sign_in", AuditEvent.success, AuditEvent.occurred_at >= since
    )
    rows = []
    for clinic in _clinics(session):
        enabled = select(User.id).where(User.id.in_(clinic_users(clinic.id)), User.is_active)
        rows.append(
            ClinicCounts(
                clinic_id=clinic.id,
                name=clinic.name,
                city=clinic.city,
                doctors=_count(session, select(Doctor.id).where(Doctor.clinic_id == clinic.id)),
                active_users=_count(session, enabled),
                signed_in_30_days=_count(session, enabled.where(User.id.in_(signed_in))),
            )
        )
    return StatisticsOut(clinics_total=len(rows), clinics=rows)


def _account(doctor: Doctor, active: bool) -> DoctorAccountOut:
    return DoctorAccountOut(
        doctor_id=doctor.id, name=doctor.full_name, specialty=doctor.specialty, active=active
    )


@router.get("/clinics", response_model=list[ClinicDoctorsOut])
def clinics_with_doctors(user: AdminUser, session: SessionDep) -> list[ClinicDoctorsOut]:
    rows = session.execute(
        select(Doctor, User.is_active)
        .join(User, User.id == Doctor.user_id)
        .order_by(Doctor.full_name, Doctor.id)
    ).all()
    return [
        ClinicDoctorsOut(
            clinic_id=clinic.id,
            name=clinic.name,
            city=clinic.city,
            doctors=[_account(d, active) for d, active in rows if d.clinic_id == clinic.id],
        )
        for clinic in _clinics(session)
    ]


@router.post("/doctors/{doctor_id}/activation", response_model=DoctorAccountOut)
def set_activation(
    doctor_id: int, body: ActivationIn, user: AdminUser, session: SessionDep
) -> DoctorAccountOut:
    """Switch a doctor account on or off. Records the doctor made are not touched."""
    doctor = session.get(Doctor, doctor_id)
    if doctor is None:
        raise HTTPException(404, "No such doctor")
    account = session.get(User, doctor.user_id, with_for_update=True)
    if account.is_active != body.active:
        account.is_active = body.active
        if not body.active:
            account.token_version += 1  # open sessions end at once, also after reactivation
        action = "activate_account" if body.active else "deactivate_account"
        audit.record(session, user, action, object_type="user", object_id=account.id)
        session.commit()
    return _account(doctor, account.is_active)
