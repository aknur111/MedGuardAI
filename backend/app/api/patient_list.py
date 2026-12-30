"""The doctor's patient list with search and status (MED-41, FR-13, UC-10).

A doctor sees the patients of the own clinic and the patients who have an active booking
there, the same set that `accessible_patient` lets the doctor open. The list holds no
clinical content beyond the status, so opening a record stays the event that is
journalled per patient (FR-06); the list itself is journalled once per request.

Status, in this order:

- `risk`: a critical alert that no doctor has answered, or a critical risk a doctor
  accepted (it stays in the regimen);
- `to_check`: a review-level alert that no doctor has answered, a patient-reported
  history entry that no doctor has confirmed yet, or a check that could not be completed
  (NFR-04): a prescription checked with missing data, a medicine or allergy that is not
  mapped to a substance, or a diagnosis without an ICD-10 code;
- `normal`: none of the above.

Alerts of a prescription that the doctor cancelled no longer count: the medicine is not
given, so its other unanswered alerts do not keep the patient at risk.
"""

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import Text, and_, case, cast, func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.api.deps import SessionDep, require_roles
from app.models import (
    Alert,
    Appointment,
    AppointmentStatus,
    Decision,
    DecisionAction,
    Doctor,
    EntryKind,
    EntrySource,
    EntryStatus,
    HistoryEntry,
    Patient,
    Prescription,
    Role,
    Severity,
    Slot,
    User,
)

router = APIRouter(tags=["patients"])

DoctorUser = Annotated[User, Depends(require_roles(Role.DOCTOR))]


class PatientStatus(StrEnum):
    RISK = "risk"
    TO_CHECK = "to_check"
    NORMAL = "normal"


class PatientListItem(BaseModel):
    id: int
    full_name: str
    birth_date: date
    sex: str
    status: PatientStatus
    # The next booked appointment with a doctor of this clinic, if there is one.
    next_appointment: datetime | None


class PatientListOut(BaseModel):
    total: int
    items: list[PatientListItem]


# Each condition is a set of patient ids that PostgreSQL builds once per query (a hashed
# subplan), not a lookup per patient, so 10,000 patients stay well under a second.


def _cancelled():
    """Prescriptions the doctor cancelled after one of their alerts."""
    return (
        select(Alert.prescription_id)
        .join(Decision, Decision.alert_id == Alert.id)
        .where(Decision.action == DecisionAction.CANCEL)
    )


def _with_unanswered(severity: Severity):
    """Patients with an alert of this level that no doctor has answered."""
    return (
        select(Prescription.patient_id)
        .join(Alert, Alert.prescription_id == Prescription.id)
        .outerjoin(Decision, Decision.alert_id == Alert.id)
        .where(
            Alert.severity == severity,
            Decision.id.is_(None),
            Prescription.id.not_in(_cancelled()),
        )
    )


def _with_accepted_critical():
    return (
        select(Prescription.patient_id)
        .join(Alert, Alert.prescription_id == Prescription.id)
        .join(Decision, Decision.alert_id == Alert.id)
        .where(
            Alert.severity == Severity.CRITICAL,
            Decision.action == DecisionAction.ACCEPT_RISK,
            Prescription.id.not_in(_cancelled()),
        )
    )


def _with_incomplete_check():
    """Patients with a prescription whose check could not cover everything (NFR-04).

    `check_gaps` is a JSON list; compared as text, so an empty list or a JSON null is no gap.
    """
    gaps = cast(Prescription.check_gaps, Text)
    return select(Prescription.patient_id).where(
        Prescription.id.not_in(_cancelled()),
        or_(
            Prescription.check_summary == "insufficient_data",
            and_(gaps.is_not(None), gaps.not_in(["[]", "null"])),
        ),
    )


def _with_unmapped_entries():
    """Patients whose chart the check cannot fully read: a medicine or allergy without a
    substance, or a diagnosis without an ICD-10 code."""
    return select(HistoryEntry.patient_id).where(
        HistoryEntry.status == EntryStatus.ACTIVE,
        or_(
            and_(
                HistoryEntry.kind.in_([EntryKind.MEDICATION, EntryKind.ALLERGY]),
                HistoryEntry.drug_id.is_(None),
            ),
            and_(
                HistoryEntry.kind == EntryKind.CONDITION,
                or_(HistoryEntry.code.is_(None), func.trim(HistoryEntry.code) == ""),
            ),
        ),
    )


def _with_reported_unconfirmed():
    return select(HistoryEntry.patient_id).where(
        HistoryEntry.source == EntrySource.PATIENT_REPORTED,
        HistoryEntry.status == EntryStatus.ACTIVE,
    )


def status_expression():
    """The status as one SQL expression, so that filtering and paging stay in the query."""
    return case(
        (
            or_(
                Patient.id.in_(_with_unanswered(Severity.CRITICAL)),
                Patient.id.in_(_with_accepted_critical()),
            ),
            PatientStatus.RISK.value,
        ),
        (
            or_(
                Patient.id.in_(_with_unanswered(Severity.REVIEW)),
                Patient.id.in_(_with_reported_unconfirmed()),
                Patient.id.in_(_with_incomplete_check()),
                Patient.id.in_(_with_unmapped_entries()),
            ),
            PatientStatus.TO_CHECK.value,
        ),
        else_=PatientStatus.NORMAL.value,
    )


def _booked_here(clinic_id: int):
    """Patients with an active booking with a doctor of this clinic."""
    return (
        select(Appointment.patient_id)
        .join(Slot, Slot.id == Appointment.slot_id)
        .join(Doctor, Doctor.id == Slot.doctor_id)
        .where(Appointment.status == AppointmentStatus.BOOKED, Doctor.clinic_id == clinic_id)
    )


def _next_appointment(clinic_id: int):
    return (
        select(func.min(Slot.starts_at))
        .join(Appointment, Appointment.slot_id == Slot.id)
        .join(Doctor, Doctor.id == Slot.doctor_id)
        .where(
            Appointment.patient_id == Patient.id,
            Appointment.status == AppointmentStatus.BOOKED,
            Doctor.clinic_id == clinic_id,
            Slot.starts_at >= datetime.now(UTC),
        )
        .scalar_subquery()
    )


def _plain(text):
    """Lower case with ё as е, so "Семенов" finds "Семёнов"."""
    return func.replace(func.lower(text), "ё", "е")


def list_patients_of(
    session: Session,
    clinic_id: int,
    q: str | None,
    status: PatientStatus | None,
    limit: int,
    offset: int,
) -> PatientListOut:
    state = status_expression().label("status")
    conditions = [or_(Patient.clinic_id == clinic_id, Patient.id.in_(_booked_here(clinic_id)))]
    words = (q or "").split()
    conditions += [
        _plain(Patient.full_name).contains(word.lower().replace("ё", "е"), autoescape=True)
        for word in words
    ]
    if status is not None:
        conditions.append(state == status.value)
    where = and_(*conditions)

    total = session.scalar(select(func.count()).select_from(Patient).where(where))
    rank = case(
        (state == PatientStatus.RISK.value, 0),
        (state == PatientStatus.TO_CHECK.value, 1),
        else_=2,
    )
    rows = session.execute(
        select(Patient, state, _next_appointment(clinic_id).label("next_appointment"))
        .where(where)
        .order_by(rank, Patient.full_name, Patient.id)
        .limit(limit)
        .offset(offset)
    )
    items = [
        PatientListItem(
            id=patient.id,
            full_name=patient.full_name,
            birth_date=patient.birth_date,
            sex=patient.sex,
            status=PatientStatus(state_value),
            next_appointment=next_at,
        )
        for patient, state_value, next_at in rows
    ]
    return PatientListOut(total=total or 0, items=items)


@router.get("/patients", response_model=PatientListOut)
def list_patients(
    user: DoctorUser,
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: PatientStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PatientListOut:
    """Patients the doctor may open: those at risk first, then to check, then by name."""
    clinic_id = session.scalar(select(Doctor.clinic_id).where(Doctor.user_id == user.id))
    if clinic_id is None:
        return PatientListOut(total=0, items=[])
    result = list_patients_of(session, clinic_id, q, status, limit, offset)
    audit.record(session, user, "list_patients")
    session.commit()
    return result
