"""Publishing and finding free time slots (UC-04, UC-09, FR-09, FR-10)."""

from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app import audit
from app.api.deps import SessionDep, require_roles
from app.models import Appointment, AppointmentStatus, Clinic, Doctor, Role, Slot, User

router = APIRouter(prefix="/slots", tags=["slots"])

# Days are counted in the local time of the clinics.
LOCAL = timezone(timedelta(hours=5))
OVERLAP = "The slots of one doctor cannot overlap"

DoctorUser = Annotated[User, Depends(require_roles(Role.DOCTOR))]
BookingUser = Annotated[User, Depends(require_roles(Role.DOCTOR, Role.PATIENT))]


class SlotIn(BaseModel):
    starts_at: AwareDatetime
    duration_minutes: int = Field(ge=5, le=240)


class SlotsIn(BaseModel):
    slots: list[SlotIn] = Field(min_length=1, max_length=50)


class SlotOut(BaseModel):
    id: int
    starts_at: datetime
    ends_at: datetime


class FreeSlotOut(SlotOut):
    doctor_id: int
    doctor: str
    specialty: str
    clinic_id: int
    clinic: str


def day_bounds(day: date, days: int = 1) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(), tzinfo=LOCAL)
    return start, start + timedelta(days=days)


def booked(slot_id=Slot.id):
    """SQL condition: the slot has an active booking."""
    return exists().where(
        Appointment.slot_id == slot_id, Appointment.status == AppointmentStatus.BOOKED
    )


def _locked_doctor(session: Session, user: User) -> Doctor:
    # The row lock makes two parallel publications of one doctor wait for each other.
    return session.scalar(select(Doctor).where(Doctor.user_id == user.id).with_for_update())


def _check_times(
    session: Session,
    doctor_id: int,
    new: list[tuple[datetime, datetime]],
    moving: int | None = None,
) -> None:
    now = datetime.now(UTC)
    if any(start <= now for start, _ in new):
        raise HTTPException(422, "A slot must be in the future")
    ordered = sorted(new)
    if any(later[0] < earlier[1] for earlier, later in zip(ordered, ordered[1:], strict=False)):
        raise HTTPException(409, OVERLAP)
    for start, end in new:
        query = select(Slot.id).where(
            Slot.doctor_id == doctor_id,
            Slot.removed_at.is_(None),
            Slot.starts_at < end,
            Slot.ends_at > start,
        )
        if moving is not None:
            query = query.where(Slot.id != moving)
        if session.scalar(query.limit(1)) is not None:
            raise HTTPException(409, OVERLAP)


def _interval(slot: SlotIn) -> tuple[datetime, datetime]:
    return slot.starts_at, slot.starts_at + timedelta(minutes=slot.duration_minutes)


def _slot_out(slot: Slot) -> SlotOut:
    return SlotOut(id=slot.id, starts_at=slot.starts_at, ends_at=slot.ends_at)


def _own_unbooked_slot(session: Session, slot_id: int, doctor: Doctor) -> Slot:
    slot = session.get(Slot, slot_id, with_for_update=True)
    if slot is None or slot.doctor_id != doctor.id:
        raise HTTPException(403, "No access to this slot")  # also for a missing one
    if slot.removed_at is not None:
        raise HTTPException(409, "The slot was removed")
    if session.scalar(select(booked(slot.id))):
        raise HTTPException(409, "Cancel the booking first")
    return slot


@router.post("", response_model=list[SlotOut], status_code=201)
def publish(body: SlotsIn, user: DoctorUser, session: SessionDep) -> list[SlotOut]:
    """Publish several slots at once; either all are accepted or none."""
    doctor = _locked_doctor(session, user)
    times = [_interval(slot) for slot in body.slots]
    _check_times(session, doctor.id, times)
    slots = [Slot(doctor_id=doctor.id, starts_at=start, ends_at=end) for start, end in times]
    session.add_all(slots)
    session.flush()
    audit.record(session, user, "publish_slots", object_type="doctor", object_id=doctor.id)
    session.commit()
    return [_slot_out(slot) for slot in sorted(slots, key=lambda s: s.starts_at)]


@router.get("/free", response_model=list[FreeSlotOut])
def free_slots(
    user: BookingUser,
    session: SessionDep,
    clinic_id: int | None = None,
    specialty: str | None = None,
    doctor_id: int | None = None,
    day: date | None = None,
) -> list[FreeSlotOut]:
    """Future slots without a booking; the filters combine."""
    query = (
        select(Slot, Doctor, Clinic)
        .join(Doctor, Doctor.id == Slot.doctor_id)
        .join(Clinic, Clinic.id == Doctor.clinic_id)
        .join(User, User.id == Doctor.user_id)
        .where(Slot.starts_at > datetime.now(UTC), Slot.removed_at.is_(None), ~booked())
        .where(User.is_active)
        .order_by(Slot.starts_at, Slot.id)
        .limit(200)
    )
    if clinic_id is not None:
        query = query.where(Doctor.clinic_id == clinic_id)
    if specialty is not None:
        query = query.where(Doctor.specialty == specialty)
    if doctor_id is not None:
        query = query.where(Doctor.id == doctor_id)
    if day is not None:
        start, end = day_bounds(day)
        query = query.where(Slot.starts_at >= start, Slot.starts_at < end)
    return [
        FreeSlotOut(
            **_slot_out(slot).model_dump(),
            doctor_id=doctor.id,
            doctor=doctor.full_name,
            specialty=doctor.specialty,
            clinic_id=clinic.id,
            clinic=clinic.name,
        )
        for slot, doctor, clinic in session.execute(query)
    ]


@router.post("/{slot_id}", response_model=SlotOut)
def change_slot(slot_id: int, body: SlotIn, user: DoctorUser, session: SessionDep) -> SlotOut:
    """Move or resize a slot that nobody has booked."""
    doctor = _locked_doctor(session, user)
    slot = _own_unbooked_slot(session, slot_id, doctor)
    start, end = _interval(body)
    _check_times(session, doctor.id, [(start, end)], moving=slot.id)
    slot.starts_at, slot.ends_at = start, end
    audit.record(session, user, "change_slot", object_type="slot", object_id=slot.id)
    session.commit()
    return _slot_out(slot)


@router.post("/{slot_id}/remove", status_code=204)
def remove_slot(slot_id: int, user: DoctorUser, session: SessionDep) -> None:
    doctor = _locked_doctor(session, user)
    slot = _own_unbooked_slot(session, slot_id, doctor)
    slot.removed_at = datetime.now(UTC)
    audit.record(session, user, "remove_slot", object_type="slot", object_id=slot.id)
    session.commit()
