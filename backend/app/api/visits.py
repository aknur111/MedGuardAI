"""The visit record: free-text note with versions and confirmed entities (FR-16, FR-18, FR-45).

Whatever proposes the entities (the extraction of MED-34 or the doctor by hand), nothing
reaches the patient history until the doctor confirms or edits it here.
"""

import enum
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, mapping
from app.api.deps import SessionDep, require_roles
from app.api.patients import AccessiblePatient, accessible_patient
from app.models import (
    Appointment,
    AppointmentStatus,
    Doctor,
    Drug,
    EntitySuggestion,
    EntryKind,
    EntrySource,
    EntryStatus,
    HistoryEntry,
    Role,
    Slot,
    User,
    Visit,
    VisitVersion,
)

router = APIRouter(tags=["visit record"])

# The note is for doctors; patients get their own views later.
DoctorUser = Annotated[User, Depends(require_roles(Role.DOCTOR))]

NOTE_LIMIT = 5000


class NoteIn(BaseModel):
    note: str = Field(max_length=NOTE_LIMIT)

    @field_validator("note")
    @classmethod
    def note_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The note is empty")
        return value


class VisitIn(NoteIn):
    appointment_id: int | None = None


class EntryOut(BaseModel):
    id: int
    kind: str
    title: str
    code: str | None
    drug_id: int | None
    details: str | None
    source: str
    recorded_at: datetime
    # False for a medicine or allergy that has no active substance yet (FR-19).
    mapped: bool


class VersionOut(BaseModel):
    version: int
    note: str
    doctor_id: int
    created_at: datetime


class VisitOut(BaseModel):
    id: int
    patient_id: int
    doctor_id: int
    appointment_id: int | None
    note: str
    version: int
    created_at: datetime
    entries: list[EntryOut]
    # Pre-visit answers of the linked appointment that were not discarded (FR-15).
    questionnaire: list[EntryOut]


class VisitDetailOut(VisitOut):
    versions: list[VersionOut]


def entry_out(entry: HistoryEntry) -> EntryOut:
    return EntryOut(
        id=entry.id,
        kind=entry.kind,
        title=entry.title,
        code=entry.code,
        drug_id=entry.drug_id,
        details=entry.details,
        source=entry.source,
        recorded_at=entry.recorded_at,
        mapped=entry.drug_id is not None or entry.kind not in ("medication", "allergy"),
    )


def _versions(session: Session, visit_id: int) -> list[VisitVersion]:
    query = select(VisitVersion).where(VisitVersion.visit_id == visit_id)
    return list(session.scalars(query.order_by(VisitVersion.version)))


def _questionnaire(session: Session, visit: Visit) -> list[HistoryEntry]:
    if visit.appointment_id is None:
        return []
    query = select(HistoryEntry).where(
        HistoryEntry.appointment_id == visit.appointment_id,
        HistoryEntry.status == EntryStatus.ACTIVE,
    )
    return list(session.scalars(query.order_by(HistoryEntry.id)))


def _visit_fields(session: Session, visit: Visit) -> dict:
    entries = session.scalars(
        select(HistoryEntry).where(HistoryEntry.visit_id == visit.id).order_by(HistoryEntry.id)
    )
    latest = session.scalar(
        select(func.max(VisitVersion.version)).where(VisitVersion.visit_id == visit.id)
    )
    return {
        "id": visit.id,
        "patient_id": visit.patient_id,
        "doctor_id": visit.doctor_id,
        "appointment_id": visit.appointment_id,
        "note": visit.note,
        "version": latest or 1,
        "created_at": visit.created_at,
        "entries": [entry_out(entry) for entry in entries],
        "questionnaire": [entry_out(entry) for entry in _questionnaire(session, visit)],
    }


def doctor_of(session: Session, user: User) -> Doctor:
    return session.scalar(select(Doctor).where(Doctor.user_id == user.id))


def readable_visit(visit_id: int, user: DoctorUser, session: SessionDep) -> Visit:
    """Doctors of the patient's clinic may read; the same answer for a missing visit."""
    visit = session.get(Visit, visit_id)
    if visit is None:
        raise HTTPException(403, "No access to this visit")
    accessible_patient(visit.patient_id, user, session)
    return visit


ReadableVisit = Annotated[Visit, Depends(readable_visit)]


def own_visit(visit: ReadableVisit, user: DoctorUser, session: SessionDep) -> Visit:
    """Only the doctor who wrote the visit may change it."""
    if visit.doctor_id != doctor_of(session, user).id:
        raise HTTPException(403, "Only the author can change this visit")
    return visit


OwnVisit = Annotated[Visit, Depends(own_visit)]


@router.post("/patients/{patient_id}/visits", response_model=VisitOut, status_code=201)
def create_visit(
    body: VisitIn, patient: AccessiblePatient, user: DoctorUser, session: SessionDep
) -> VisitOut:
    doctor = doctor_of(session, user)
    if body.appointment_id is not None:
        appointment = session.get(Appointment, body.appointment_id)
        slot = session.get(Slot, appointment.slot_id) if appointment else None
        if (
            slot is None
            or appointment.patient_id != patient.id
            or appointment.status != AppointmentStatus.BOOKED
            or slot.doctor_id != doctor.id
        ):
            raise HTTPException(422, "The appointment does not belong to this doctor and patient")

    visit = Visit(
        patient_id=patient.id,
        doctor_id=doctor.id,
        appointment_id=body.appointment_id,
        note=body.note,
    )
    session.add(visit)
    session.flush()
    session.add(VisitVersion(visit_id=visit.id, version=1, note=body.note, doctor_id=doctor.id))
    audit.record(session, user, "create_visit", object_type="visit", object_id=visit.id)
    session.commit()
    return VisitOut(**_visit_fields(session, visit))


@router.get("/patients/{patient_id}/visits", response_model=list[VisitOut])
def list_visits(
    patient: AccessiblePatient, user: DoctorUser, session: SessionDep
) -> list[VisitOut]:
    visits = session.scalars(
        select(Visit)
        .where(Visit.patient_id == patient.id)
        .order_by(Visit.created_at.desc(), Visit.id.desc())
    ).all()
    result = [VisitOut(**_visit_fields(session, visit)) for visit in visits]
    audit.record(session, user, "open_record", object_type="patient", object_id=patient.id)
    session.commit()
    return result


@router.get("/visits/{visit_id}", response_model=VisitDetailOut)
def read_visit(visit: ReadableVisit, user: DoctorUser, session: SessionDep) -> VisitDetailOut:
    detail = VisitDetailOut(
        **_visit_fields(session, visit),
        versions=[
            VersionOut(
                version=item.version,
                note=item.note,
                doctor_id=item.doctor_id,
                created_at=item.created_at,
            )
            for item in _versions(session, visit.id)
        ],
    )
    audit.record(session, user, "open_record", object_type="visit", object_id=visit.id)
    session.commit()
    return detail


@router.post("/visits/{visit_id}/versions", response_model=VisitOut, status_code=201)
def add_version(body: NoteIn, visit: OwnVisit, user: DoctorUser, session: SessionDep) -> VisitOut:
    """Edit the note. Earlier texts are kept."""
    # The row lock keeps two parallel edits from taking the same version number.
    session.refresh(visit, with_for_update=True)
    latest = _versions(session, visit.id)[-1].version
    session.add(
        VisitVersion(
            visit_id=visit.id, version=latest + 1, note=body.note, doctor_id=visit.doctor_id
        )
    )
    visit.note = body.note
    audit.record(session, user, "edit_visit", object_type="visit", object_id=visit.id)
    session.commit()
    return VisitOut(**_visit_fields(session, visit))


class Verdict(enum.StrEnum):
    CONFIRM = "confirm"
    EDIT = "edit"
    REJECT = "reject"


class EntityIn(BaseModel):
    """One suggestion and what the doctor decided about it."""

    verdict: Verdict
    kind: EntryKind
    title: str = Field(min_length=1, max_length=300)
    code: str | None = Field(default=None, pattern=r"^[A-Z][0-9]{2}(\.[0-9]{1,2})?$")
    drug_id: int | None = None
    details: str | None = Field(default=None, max_length=2000)
    # The model suggestion this answers (POST /visits/{id}/extract), if any (MED-34).
    suggestion_id: int | None = None

    @field_validator("title")
    @classmethod
    def title_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The title is empty")
        return value.strip()


class EntitiesIn(BaseModel):
    entities: list[EntityIn] = Field(min_length=1, max_length=50)


class EntitiesOut(BaseModel):
    saved: list[EntryOut]
    already_in_history: list[EntryOut]
    rejected: int


def _same_entry(entry: HistoryEntry, item: EntityIn) -> bool:
    """Only an identical entry counts; a changed dose or code is a new statement."""
    return (
        entry.kind == item.kind
        and entry.title.casefold() == item.title.casefold()
        and entry.code == item.code
        and entry.drug_id == item.drug_id
        and entry.details == item.details
    )


@router.post("/visits/{visit_id}/entities", response_model=EntitiesOut, status_code=201)
def decide_entities(
    body: EntitiesIn, visit: OwnVisit, user: DoctorUser, session: SessionDep
) -> EntitiesOut:
    """Store the confirmed and edited entities in the history; rejected ones are not stored."""
    # A medicine, allergy or diagnosis typed by hand gets its substance or ICD-10 code
    # from its name, the same way a suggestion does, unless the doctor chose one.
    names: dict[str, int] | None = None
    for item in body.entities:
        if item.drug_id is None and item.kind in (EntryKind.MEDICATION, EntryKind.ALLERGY):
            names = names if names is not None else mapping.drug_names(session)
            item.drug_id = mapping.drug_for(
                session, item.title, names, allergy=item.kind == EntryKind.ALLERGY
            )
        if item.code is None and item.kind in (EntryKind.CONDITION, EntryKind.PAST_ILLNESS):
            item.code = mapping.condition_code(item.title)
    wanted = {item.drug_id for item in body.entities if item.drug_id is not None}
    known = set(session.scalars(select(Drug.id).where(Drug.id.in_(wanted))))
    if wanted - known:
        raise HTTPException(422, "Unknown medicine")
    answered = [item.suggestion_id for item in body.entities if item.suggestion_id is not None]
    suggestions = {
        row.id: row
        for row in session.scalars(
            select(EntitySuggestion).where(EntitySuggestion.id.in_(answered)).with_for_update()
        )
    }
    if len(set(answered)) != len(answered) or any(
        suggestion_id not in suggestions
        or suggestions[suggestion_id].visit_id != visit.id
        or suggestions[suggestion_id].decision != "pending"
        for suggestion_id in answered
    ):
        raise HTTPException(422, "A suggestion is unknown, of another visit or already answered")
    if suggestions:
        # The same row lock as a new version takes, so the note cannot change in between.
        session.execute(select(Visit.id).where(Visit.id == visit.id).with_for_update())
        latest = _versions(session, visit.id)[-1].version
        if any(row.visit_version != latest for row in suggestions.values()):
            raise HTTPException(
                409, "A suggestion was made for an earlier version of the note; extract again"
            )

    active = list(
        session.scalars(
            select(HistoryEntry).where(
                HistoryEntry.patient_id == visit.patient_id,
                HistoryEntry.status == EntryStatus.ACTIVE,
            )
        )
    )
    saved: list[HistoryEntry] = []
    existing: list[HistoryEntry] = []
    rejected = 0
    for item in body.entities:
        suggestion = suggestions.get(item.suggestion_id)
        if suggestion is not None:
            suggestion.decision = item.verdict.value
        if item.verdict == Verdict.REJECT:
            rejected += 1
            audit.record(session, user, "reject_entity", object_type="visit", object_id=visit.id)
            continue
        entry = next((e for e in active if _same_entry(e, item)), None)
        if entry is None:
            entry = HistoryEntry(
                patient_id=visit.patient_id,
                kind=item.kind,
                title=item.title,
                code=item.code,
                drug_id=item.drug_id,
                details=item.details,
                source=EntrySource.VISIT_RECORD,
                status=EntryStatus.ACTIVE,
                confirmed_by=visit.doctor_id,
                visit_id=visit.id,
            )
            session.add(entry)
            session.flush()
            active.append(entry)
            saved.append(entry)
        else:
            existing.append(entry)
        if suggestion is not None:
            suggestion.history_entry_id = entry.id
        audit.record(
            session,
            user,
            f"{item.verdict.value}_entity",
            object_type="history_entry",
            object_id=entry.id,
        )
    session.commit()
    return EntitiesOut(
        saved=[entry_out(entry) for entry in saved],
        already_in_history=[entry_out(entry) for entry in existing],
        rejected=rejected,
    )
