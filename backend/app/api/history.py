"""Medical history: what the patient reports and what the doctor makes of it.

FR-05: the patient keeps the own entries, labelled patient-reported with a date.
FR-07: the doctor confirms, corrects or rejects them.
Nothing is deleted: a replaced or removed entry stays in the log and is not used by
the safety check.
"""

import enum
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, icd10
from app.api.deps import SessionDep, require_roles
from app.api.patients import AccessiblePatient, ClinicalUser, accessible_patient
from app.models import (
    Doctor,
    Drug,
    EntryKind,
    EntrySource,
    EntryStatus,
    HistoryEntry,
    Role,
    User,
)

router = APIRouter(tags=["medical history"])

PatientUser = Annotated[User, Depends(require_roles(Role.PATIENT))]
DoctorUser = Annotated[User, Depends(require_roles(Role.DOCTOR))]


class EntryIn(BaseModel):
    kind: EntryKind
    title: str = Field(min_length=1, max_length=300)
    code: str | None = Field(default=None, pattern=icd10.CODE_PATTERN)
    drug_id: int | None = None
    # For an allergy the reaction, for a medicine the dose, otherwise remarks.
    details: str | None = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def title_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The title is empty")
        return value.strip()

    @model_validator(mode="after")
    def code_and_drug_fit_the_kind(self) -> "EntryIn":
        if self.code and self.kind not in (EntryKind.CONDITION, EntryKind.PAST_ILLNESS):
            raise ValueError("Only a condition or past illness has an ICD-10 code")
        if self.drug_id is not None and self.kind not in (EntryKind.MEDICATION, EntryKind.ALLERGY):
            raise ValueError("Only a medicine or an allergy names a drug")
        return self


class HistoryOut(BaseModel):
    id: int
    kind: EntryKind
    title: str
    code: str | None
    code_name: str | None
    drug_id: int | None
    details: str | None
    source: EntrySource
    status: EntryStatus
    mapped: bool
    recorded_at: datetime
    replaces_id: int | None


class Verdict(enum.StrEnum):
    CONFIRM = "confirm"
    CORRECT = "correct"
    REJECT = "reject"


class ReviewIn(BaseModel):
    verdict: Verdict
    # The corrected entry; needed for "correct" only.
    entry: EntryIn | None = None

    @model_validator(mode="after")
    def correction_has_the_new_values(self) -> "ReviewIn":
        if (self.verdict == Verdict.CORRECT) != (self.entry is not None):
            raise ValueError("Send the corrected entry with 'correct' and only then")
        return self


def history_out(entry: HistoryEntry) -> HistoryOut:
    return HistoryOut(
        id=entry.id,
        kind=entry.kind,
        title=entry.title,
        code=entry.code,
        code_name=icd10.name_of(entry.code),
        drug_id=entry.drug_id,
        details=entry.details,
        source=entry.source,
        status=entry.status,
        mapped=entry.drug_id is not None
        or entry.kind not in (EntryKind.MEDICATION, EntryKind.ALLERGY),
        recorded_at=entry.recorded_at,
        replaces_id=entry.replaces_id,
    )


def new_entry(
    session: Session,
    patient_id: int,
    values: EntryIn,
    source: EntrySource,
    *,
    confirmed_by: int | None = None,
    replaces: HistoryEntry | None = None,
) -> HistoryEntry:
    if values.drug_id is not None and session.get(Drug, values.drug_id) is None:
        raise HTTPException(422, "Unknown medicine")
    entry = HistoryEntry(
        patient_id=patient_id,
        kind=values.kind,
        title=values.title,
        code=values.code,
        drug_id=values.drug_id,
        details=values.details,
        source=source,
        status=EntryStatus.ACTIVE,
        confirmed_by=confirmed_by,
        replaces_id=replaces.id if replaces else None,
        # A corrected questionnaire answer still belongs to its appointment.
        appointment_id=replaces.appointment_id if replaces else None,
    )
    session.add(entry)
    session.flush()
    return entry


def _entry(entry_id: int, user: ClinicalUser, session: SessionDep) -> HistoryEntry:
    """The entry, if the caller may reach its patient. A missing one looks forbidden."""
    entry = session.get(HistoryEntry, entry_id, with_for_update=True)
    if entry is None:
        raise HTTPException(403, "No access to this entry")
    accessible_patient(entry.patient_id, user, session)
    return entry


Entry = Annotated[HistoryEntry, Depends(_entry)]


def _still_patient_reported(entry: HistoryEntry) -> None:
    if entry.status != EntryStatus.ACTIVE or entry.source != EntrySource.PATIENT_REPORTED:
        raise HTTPException(409, "Only an active patient-reported entry can be changed")


def _journal(session: Session, user: User, action: str, entry: HistoryEntry) -> None:
    audit.record(session, user, action, object_type="history_entry", object_id=entry.id)


@router.get("/patients/{patient_id}/history", response_model=list[HistoryOut])
def read_history(
    patient: AccessiblePatient, user: ClinicalUser, session: SessionDep
) -> list[HistoryOut]:
    """Every entry with its label, date and status, oldest first."""
    entries = session.scalars(
        select(HistoryEntry)
        .where(HistoryEntry.patient_id == patient.id)
        .order_by(HistoryEntry.recorded_at, HistoryEntry.id)
    )
    result = [history_out(entry) for entry in entries]
    if user.role is Role.DOCTOR:
        audit.record(session, user, "open_record", object_type="patient", object_id=patient.id)
        session.commit()
    return result


@router.post("/patients/{patient_id}/history", response_model=HistoryOut, status_code=201)
def add_entry(
    body: EntryIn, patient: AccessiblePatient, user: PatientUser, session: SessionDep
) -> HistoryOut:
    entry = new_entry(session, patient.id, body, EntrySource.PATIENT_REPORTED)
    _journal(session, user, "add_entry", entry)
    session.commit()
    return history_out(entry)


@router.post("/history/{entry_id}", response_model=HistoryOut, status_code=201)
def edit_entry(body: EntryIn, entry: Entry, user: PatientUser, session: SessionDep) -> HistoryOut:
    """The patient's edit makes a new entry; the old text stays in the log."""
    _still_patient_reported(entry)
    changed = new_entry(
        session, entry.patient_id, body, EntrySource.PATIENT_REPORTED, replaces=entry
    )
    entry.status = EntryStatus.WITHDRAWN
    _journal(session, user, "edit_entry", changed)
    session.commit()
    return history_out(changed)


@router.post("/history/{entry_id}/withdraw", response_model=HistoryOut)
def withdraw_entry(entry: Entry, user: PatientUser, session: SessionDep) -> HistoryOut:
    """The patient says an entry no longer applies, for example a finished medicine."""
    _still_patient_reported(entry)
    entry.status = EntryStatus.WITHDRAWN
    _journal(session, user, "withdraw_entry", entry)
    session.commit()
    return history_out(entry)


@router.post("/history/{entry_id}/review", response_model=HistoryOut)
def review_entry(body: ReviewIn, entry: Entry, user: DoctorUser, session: SessionDep) -> HistoryOut:
    """FR-07. Returns the entry that counts now, or the rejected one."""
    _still_patient_reported(entry)
    doctor_id = session.scalar(select(Doctor.id).where(Doctor.user_id == user.id))
    result = entry
    if body.verdict == Verdict.CONFIRM:
        entry.source = EntrySource.DOCTOR_CONFIRMED
        entry.confirmed_by = doctor_id
    elif body.verdict == Verdict.REJECT:
        entry.status = EntryStatus.REJECTED
        entry.confirmed_by = doctor_id
    else:
        result = new_entry(
            session,
            entry.patient_id,
            body.entry,
            EntrySource.DOCTOR_CONFIRMED,
            confirmed_by=doctor_id,
            replaces=entry,
        )
        entry.status = EntryStatus.WITHDRAWN
    _journal(session, user, f"{body.verdict.value}_entry", result)
    session.commit()
    return history_out(result)


@router.post("/history/{entry_id}/stop", response_model=HistoryOut)
def stop_medicine(entry: Entry, user: DoctorUser, session: SessionDep) -> HistoryOut:
    """The doctor records that a medicine is no longer taken.

    Whatever its source, so that a finished course stops raising alerts. The entry stays
    in the log. Allergies and diagnoses cannot be ended this way.
    """
    if entry.kind != EntryKind.MEDICATION or entry.status != EntryStatus.ACTIVE:
        raise HTTPException(409, "Only an active medicine can be stopped")
    entry.status = EntryStatus.WITHDRAWN
    _journal(session, user, "stop_medicine", entry)
    session.commit()
    return history_out(entry)
