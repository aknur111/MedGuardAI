"""Booking, cancelling, the doctor's day and the pre-visit questionnaire.

FR-11, FR-12, FR-15, FR-45. A booking opens the patient's record to the doctors of the
booked clinic; see `app.api.patients.accessible_patient`.
"""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.deps import SessionDep, require_roles
from app.api.slots import booked, day_bounds
from app.models import (
    Appointment,
    AppointmentStatus,
    Clinic,
    Doctor,
    EntryKind,
    EntrySource,
    EntryStatus,
    HistoryEntry,
    Patient,
    Role,
    Slot,
    User,
)

router = APIRouter(tags=["booking"])

PatientUser = Annotated[User, Depends(require_roles(Role.PATIENT))]
DoctorUser = Annotated[User, Depends(require_roles(Role.DOCTOR))]
ClinicalUser = Annotated[User, Depends(require_roles(Role.DOCTOR, Role.PATIENT))]

QUESTIONNAIRE_TITLE = "Анкета перед приёмом"


class AppointmentOut(BaseModel):
    id: int
    slot_id: int
    status: AppointmentStatus
    starts_at: datetime
    ends_at: datetime
    doctor: str
    specialty: str
    clinic: str


class DoctorAppointmentOut(BaseModel):
    """What the doctor needs on the day list; the record is opened by patient_id."""

    id: int
    starts_at: datetime
    ends_at: datetime
    patient_id: int
    patient: str


class QuestionnaireIn(BaseModel):
    complaints: str = Field(min_length=1, max_length=600)
    since: str | None = Field(default=None, max_length=200)
    medicines_taken: str | None = Field(default=None, max_length=600)
    remarks: str | None = Field(default=None, max_length=400)

    @field_validator("complaints")
    @classmethod
    def complaints_are_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Describe the complaint")
        return value.strip()

    def as_text(self) -> str:
        lines = [
            ("Жалобы", self.complaints),
            ("С какого времени", self.since),
            ("Что уже принимали", self.medicines_taken),
            ("Дополнительно", self.remarks),
        ]
        return "\n".join(
            f"{label}: {text.strip()}" for label, text in lines if text and text.strip()
        )


class QuestionnaireOut(BaseModel):
    entry_id: int
    appointment_id: int
    source: EntrySource
    text: str
    recorded_at: datetime


def _own_patient(session: Session, user: User, *, lock: bool = False) -> Patient:
    query = select(Patient).where(Patient.user_id == user.id)
    patient = session.scalar(query.with_for_update() if lock else query)
    if patient is None:
        raise HTTPException(409, "Create a patient profile before booking")
    return patient


def _appointment_out(session: Session, appointment: Appointment) -> AppointmentOut:
    slot = session.get(Slot, appointment.slot_id)
    doctor = session.get(Doctor, slot.doctor_id)
    return AppointmentOut(
        id=appointment.id,
        slot_id=slot.id,
        status=appointment.status,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        doctor=doctor.full_name,
        specialty=doctor.specialty,
        clinic=session.get(Clinic, doctor.clinic_id).name,
    )


def _visible_appointment(
    session: Session, appointment_id: int, user: User
) -> tuple[Appointment, Slot]:
    """The patient's own booking, or a booking of the doctor's own slot."""
    appointment = session.get(Appointment, appointment_id, with_for_update=True)
    if appointment is not None:
        slot = session.get(Slot, appointment.slot_id)
        if user.role is Role.PATIENT:
            owner = session.get(Patient, appointment.patient_id).user_id
        else:
            owner = session.get(Doctor, slot.doctor_id).user_id
        if owner == user.id:
            return appointment, slot
    raise HTTPException(403, "No access to this appointment")


@router.post("/slots/{slot_id}/book", response_model=AppointmentOut, status_code=201)
def book(slot_id: int, user: PatientUser, session: SessionDep) -> AppointmentOut:
    # Locking the patient serialises this patient's bookings, so that two requests for
    # different slots at the same time cannot both pass the overlap check below.
    patient = _own_patient(session, user, lock=True)
    # Locking the slot makes parallel attempts wait; only the first one finds it free.
    slot = session.get(Slot, slot_id, with_for_update=True)
    if slot is None or slot.removed_at is not None or slot.starts_at <= datetime.now(UTC):
        raise HTTPException(409, "This time is not available")
    if session.scalar(select(booked(slot.id))):
        raise HTTPException(409, "This time is already booked")
    clash = session.scalar(
        select(Appointment.id)
        .join(Slot, Slot.id == Appointment.slot_id)
        .where(
            Appointment.patient_id == patient.id,
            Appointment.status == AppointmentStatus.BOOKED,
            Slot.starts_at < slot.ends_at,
            Slot.ends_at > slot.starts_at,
        )
        .limit(1)
    )
    if clash is not None:
        raise HTTPException(409, "You already have an appointment at this time")

    appointment = Appointment(slot_id=slot.id, patient_id=patient.id)
    session.add(appointment)
    try:
        session.flush()
    except IntegrityError as error:  # the unique index is the last line of defence
        raise HTTPException(409, "This time is already booked") from error
    audit.record(session, user, "book", object_type="appointment", object_id=appointment.id)
    session.commit()
    return _appointment_out(session, appointment)


@router.get("/appointments/mine", response_model=list[AppointmentOut])
def my_appointments(user: PatientUser, session: SessionDep) -> list[AppointmentOut]:
    patient = _own_patient(session, user)
    appointments = session.scalars(
        select(Appointment)
        .join(Slot, Slot.id == Appointment.slot_id)
        .where(Appointment.patient_id == patient.id)
        .order_by(Slot.starts_at, Appointment.id)
    )
    return [_appointment_out(session, appointment) for appointment in appointments]


@router.get("/appointments", response_model=list[DoctorAppointmentOut])
def doctor_appointments(
    user: DoctorUser,
    session: SessionDep,
    day: date,
    days: Annotated[int, Query(ge=1, le=7)] = 1,
) -> list[DoctorAppointmentOut]:
    """The booked slots of this doctor for a day or a week, in time order."""
    start, end = day_bounds(day, days)
    rows = session.execute(
        select(Appointment, Slot, Patient)
        .join(Slot, Slot.id == Appointment.slot_id)
        .join(Patient, Patient.id == Appointment.patient_id)
        .join(Doctor, Doctor.id == Slot.doctor_id)
        .where(
            Doctor.user_id == user.id,
            Appointment.status == AppointmentStatus.BOOKED,
            Slot.starts_at >= start,
            Slot.starts_at < end,
        )
        .order_by(Slot.starts_at)
    )
    return [
        DoctorAppointmentOut(
            id=appointment.id,
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
            patient_id=patient.id,
            patient=patient.full_name,
        )
        for appointment, slot, patient in rows
    ]


@router.post("/appointments/{appointment_id}/cancel", response_model=AppointmentOut)
def cancel(appointment_id: int, user: ClinicalUser, session: SessionDep) -> AppointmentOut:
    """The patient, or the doctor of the slot, releases a future booking."""
    appointment, slot = _visible_appointment(session, appointment_id, user)
    if appointment.status != AppointmentStatus.BOOKED or slot.starts_at <= datetime.now(UTC):
        raise HTTPException(409, "Only a future booking can be cancelled")
    appointment.status = AppointmentStatus.CANCELLED
    audit.record(
        session, user, "cancel_booking", object_type="appointment", object_id=appointment.id
    )
    session.commit()
    return _appointment_out(session, appointment)


@router.post(
    "/appointments/{appointment_id}/questionnaire",
    response_model=QuestionnaireOut,
    status_code=201,
)
def answer_questionnaire(
    appointment_id: int, body: QuestionnaireIn, user: PatientUser, session: SessionDep
) -> QuestionnaireOut:
    """Store the answers as a patient-reported remark of this appointment (FR-15).

    A second answer replaces the first one. The doctor can confirm, correct or reject
    it like any other patient-reported entry.
    """
    appointment, slot = _visible_appointment(session, appointment_id, user)
    if appointment.status != AppointmentStatus.BOOKED or slot.starts_at <= datetime.now(UTC):
        raise HTTPException(409, "The questionnaire is open only before a booked appointment")
    earlier = session.scalar(
        select(HistoryEntry).where(
            HistoryEntry.appointment_id == appointment.id,
            HistoryEntry.status == EntryStatus.ACTIVE,
        )
    )
    if earlier is not None and earlier.source != EntrySource.PATIENT_REPORTED:
        raise HTTPException(409, "The doctor has already reviewed the answers")
    entry = HistoryEntry(
        patient_id=appointment.patient_id,
        kind=EntryKind.NOTE,
        title=QUESTIONNAIRE_TITLE,
        details=body.as_text(),
        source=EntrySource.PATIENT_REPORTED,
        status=EntryStatus.ACTIVE,
        appointment_id=appointment.id,
        replaces_id=earlier.id if earlier else None,
    )
    session.add(entry)
    if earlier is not None:
        earlier.status = EntryStatus.WITHDRAWN
    session.flush()
    audit.record(session, user, "questionnaire", object_type="history_entry", object_id=entry.id)
    session.commit()
    return QuestionnaireOut(
        entry_id=entry.id,
        appointment_id=appointment.id,
        source=entry.source,
        text=entry.details,
        recorded_at=entry.recorded_at,
    )
