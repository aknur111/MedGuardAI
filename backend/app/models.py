"""Database tables. Names follow the use case catalogue (docs/07-use-case-catalogue.md)."""

import enum
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map = {datetime: DateTime(timezone=True)}


def _enum(cls: type[enum.StrEnum], name: str) -> Enum:
    return Enum(
        cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [member.value for member in members],
    )


class Role(enum.StrEnum):
    DOCTOR = "doctor"
    PATIENT = "patient"
    ADMINISTRATOR = "administrator"


class EntryKind(enum.StrEnum):
    CONDITION = "condition"
    PAST_ILLNESS = "past_illness"
    ALLERGY = "allergy"
    MEDICATION = "medication"
    NOTE = "note"


class EntrySource(enum.StrEnum):
    PATIENT_REPORTED = "patient_reported"
    DOCTOR_CONFIRMED = "doctor_confirmed"
    VISIT_RECORD = "visit_record"


class EntryStatus(enum.StrEnum):
    ACTIVE = "active"
    # Refused by a doctor. Kept in the log, never used by the safety check.
    REJECTED = "rejected"
    # Removed or replaced by a newer entry. Kept in the log for the same reason.
    WITHDRAWN = "withdrawn"


class AppointmentStatus(enum.StrEnum):
    BOOKED = "booked"
    CANCELLED = "cancelled"


class RuleKind(enum.StrEnum):
    INTERACTION = "interaction"
    ALLERGY = "allergy"
    CONTRAINDICATION = "contraindication"
    DUPLICATION = "duplication"
    DOSE = "dose"


class Severity(enum.StrEnum):
    CRITICAL = "critical"
    REVIEW = "review"
    INFORMATIONAL = "informational"


class DecisionAction(enum.StrEnum):
    ACCEPT_RISK = "accept_risk"
    CHANGE = "change"
    CANCEL = "cancel"


class ScheduleStatus(enum.StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    SUPERSEDED = "superseded"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(String(120), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    failed_attempts: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    locked_until: Mapped[datetime | None]
    # Raised on sign-out so that tokens issued earlier stop working.
    token_version: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Clinic(Base):
    __tablename__ = "clinics"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    city: Mapped[str] = mapped_column(String(100))


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    specialty: Mapped[str] = mapped_column(String(100))


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Empty for synthetic patients that have no account.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)
    clinic_id: Mapped[int | None] = mapped_column(ForeignKey("clinics.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(200), index=True)
    birth_date: Mapped[date]
    sex: Mapped[str] = mapped_column(String(1))
    phone: Mapped[str | None] = mapped_column(String(32))

    __table_args__ = (
        CheckConstraint("sex in ('f', 'm')", name="sex"),
        # One profile per phone number (FR-04); synthetic patients may have none.
        Index("uq_patients_phone", "phone", unique=True),
    )


class HistoryEntry(Base):
    __tablename__ = "history_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    kind: Mapped[EntryKind] = mapped_column(_enum(EntryKind, "entry_kind"))
    # ICD-10 code for conditions; empty when unknown.
    code: Mapped[str | None] = mapped_column(String(16))
    drug_id: Mapped[int | None] = mapped_column(ForeignKey("drugs.id"))
    title: Mapped[str] = mapped_column(String(300))
    details: Mapped[str | None] = mapped_column(Text)
    source: Mapped[EntrySource] = mapped_column(_enum(EntrySource, "entry_source"))
    status: Mapped[EntryStatus] = mapped_column(
        _enum(EntryStatus, "entry_status"), default=EntryStatus.ACTIVE, server_default="active"
    )
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("doctors.id"))
    # The visit whose record this entry came from, if it did.
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("visits.id"), index=True)
    # The booking whose pre-visit questionnaire this entry is, if it is one.
    appointment_id: Mapped[int | None] = mapped_column(ForeignKey("appointments.id"), index=True)
    # The entry this one corrected, if any.
    replaces_id: Mapped[int | None] = mapped_column(ForeignKey("history_entries.id"))
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Slot(Base):
    __tablename__ = "slots"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    # Set instead of deleting, because earlier cancelled bookings still point here.
    removed_at: Mapped[datetime | None]

    __table_args__ = (
        Index(
            "uq_slots_doctor_start",
            "doctor_id",
            "starts_at",
            unique=True,
            postgresql_where=text("removed_at is null"),
        ),
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
    )


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"))
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    status: Mapped[AppointmentStatus] = mapped_column(
        _enum(AppointmentStatus, "appointment_status"),
        default=AppointmentStatus.BOOKED,
        server_default="booked",
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # One slot can hold only one active booking (FR-11).
    __table_args__ = (
        Index(
            "uq_appointments_booked_slot",
            "slot_id",
            unique=True,
            postgresql_where=text("status = 'booked'"),
        ),
    )


class Visit(Base):
    __tablename__ = "visits"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    appointment_id: Mapped[int | None] = mapped_column(ForeignKey("appointments.id"))
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class VisitVersion(Base):
    """Every text a visit note ever had (FR-16). Visit.note holds the latest one."""

    __tablename__ = "visit_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    visit_id: Mapped[int] = mapped_column(ForeignKey("visits.id"), index=True)
    version: Mapped[int]
    note: Mapped[str] = mapped_column(Text)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (UniqueConstraint("visit_id", "version", name="uq_visit_versions_number"),)


class EntitySuggestion(Base):
    """What the language model proposed for a visit note, and what the doctor did with it.

    Kept so that accepted, edited and rejected suggestions can be counted (Section 9,
    MED-34); the history itself only receives what the doctor confirmed (FR-18).
    """

    __tablename__ = "entity_suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    visit_id: Mapped[int] = mapped_column(ForeignKey("visits.id"), index=True)
    visit_version: Mapped[int]
    model: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(String(300))
    dose: Mapped[str | None] = mapped_column(String(100))
    frequency: Mapped[str | None] = mapped_column(String(100))
    drug_id: Mapped[int | None] = mapped_column(ForeignKey("drugs.id"))
    code: Mapped[str | None] = mapped_column(String(16))
    # pending until the doctor answers; then confirm, edit or reject.
    decision: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")
    history_entry_id: Mapped[int | None] = mapped_column(ForeignKey("history_entries.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "decision in ('pending', 'confirm', 'edit', 'reject')", name="decision_value"
        ),
    )


class Drug(Base):
    __tablename__ = "drugs"

    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient: Mapped[str] = mapped_column(String(200), unique=True)
    drug_class: Mapped[str | None] = mapped_column(String(100), index=True)
    rxcui: Mapped[str | None] = mapped_column(String(32))


class DrugName(Base):
    """Brand and generic names that map to one active ingredient."""

    __tablename__ = "drug_names"

    id: Mapped[int] = mapped_column(primary_key=True)
    drug_id: Mapped[int] = mapped_column(ForeignKey("drugs.id"), index=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    is_brand: Mapped[bool] = mapped_column(default=False, server_default=text("false"))


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    kind: Mapped[RuleKind] = mapped_column(_enum(RuleKind, "rule_kind"), index=True)
    severity: Mapped[Severity] = mapped_column(_enum(Severity, "rule_severity"))
    drug_id: Mapped[int | None] = mapped_column(ForeignKey("drugs.id"), index=True)
    other_drug_id: Mapped[int | None] = mapped_column(ForeignKey("drugs.id"))
    drug_class: Mapped[str | None] = mapped_column(String(100))
    # Allergy rules: the class that cross-reacts with drug_class.
    other_drug_class: Mapped[str | None] = mapped_column(String(100))
    condition_code: Mapped[str | None] = mapped_column(String(16))
    mechanism: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(200))
    source_version: Mapped[str] = mapped_column(String(50))
    source_date: Mapped[date]
    active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))


class DoseLimit(Base):
    """Label range of a substance for an age window, in milligrams (FR-26)."""

    __tablename__ = "dose_limits"

    id: Mapped[int] = mapped_column(primary_key=True)
    drug_id: Mapped[int] = mapped_column(ForeignKey("drugs.id"), index=True)
    min_age_years: Mapped[int]
    max_age_years: Mapped[int | None]
    max_single_mg: Mapped[float]
    max_daily_mg: Mapped[float]
    source: Mapped[str] = mapped_column(String(200))
    source_version: Mapped[str] = mapped_column(String(50))
    source_date: Mapped[date]

    __table_args__ = (
        CheckConstraint("max_single_mg > 0 and max_daily_mg > 0", name="positive_limits"),
    )


class LabelChunk(Base):
    __tablename__ = "label_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    drug_id: Mapped[int] = mapped_column(ForeignKey("drugs.id"), index=True)
    section: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(200))
    source_version: Mapped[str] = mapped_column(String(50))
    source_date: Mapped[date]
    # Where the passage can be read in full (DailyMed), and a hash to spot duplicates.
    source_url: Mapped[str | None] = mapped_column(String(300))
    content_hash: Mapped[str | None] = mapped_column(String(64))
    # bge-m3 vectors (MED-28); searched by cosine distance through the HNSW index.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1024))

    __table_args__ = (
        Index(
            "ix_label_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("visits.id"))
    drug_id: Mapped[int] = mapped_column(ForeignKey("drugs.id"))
    dose_mg: Mapped[float]
    times_per_day: Mapped[int]
    duration_days: Mapped[int]
    intake_condition: Mapped[str | None] = mapped_column(String(100))
    # Outcome of the automatic safety check, kept so that it can be shown again unchanged.
    check_summary: Mapped[str | None] = mapped_column(String(30))
    dose_status: Mapped[str | None] = mapped_column(String(30))
    check_gaps: Mapped[list[str] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        CheckConstraint("dose_mg > 0", name="dose_positive"),
        CheckConstraint("times_per_day > 0", name="times_positive"),
        CheckConstraint("duration_days > 0", name="duration_positive"),
    )


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id"), index=True)
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("rules.id"))
    kind: Mapped[RuleKind] = mapped_column(_enum(RuleKind, "alert_kind"))
    severity: Mapped[Severity] = mapped_column(_enum(Severity, "alert_severity"))
    patient_factor: Mapped[str] = mapped_column(String(300))
    # One line for the doctor (FR-28); the elements below are kept next to it.
    message: Mapped[str] = mapped_column(Text)
    rule_code: Mapped[str] = mapped_column(String(32))
    conflicting_item: Mapped[str] = mapped_column(String(300))
    mechanism: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(200))
    source_version: Mapped[str] = mapped_column(String(50))
    source_date: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AlertExplanation(Base):
    """The doctor-facing text of an alert (MED-33, FR-32).

    Kept apart from the alert so that the model cannot touch what the engine decided
    (NFR-03). `mode` is "generated" when the text comes from the model and was checked
    against the cited label passages, "fallback" when the rule text is shown instead.
    """

    __tablename__ = "alert_explanations"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), unique=True)
    mode: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(String(300))
    model: Mapped[str] = mapped_column(String(100))
    # label_chunks ids the text cites, and every sentence the model wrote with its check.
    passage_ids: Mapped[list[int]] = mapped_column(JSON)
    sentences: Mapped[list[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (CheckConstraint("mode in ('generated', 'fallback')", name="mode_value"),)


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    action: Mapped[DecisionAction] = mapped_column(_enum(DecisionAction, "decision_action"))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Accepting a risk always needs a written reason (FR-29), and an alert gets one answer.
    __table_args__ = (
        CheckConstraint(
            "action <> 'accept_risk' or length(trim(coalesce(comment, ''))) > 0",
            name="accept_needs_comment",
        ),
        UniqueConstraint("alert_id", name="uq_decisions_alert_id"),
    )


class Schedule(Base):
    """A daily intake schedule (FR-33). The patient sees it only once approved."""

    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    start_date: Mapped[date]
    status: Mapped[ScheduleStatus] = mapped_column(
        _enum(ScheduleStatus, "schedule_status"),
        default=ScheduleStatus.DRAFT,
        server_default="draft",
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    approved_at: Mapped[datetime | None]


class ScheduleItem(Base):
    __tablename__ = "schedule_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("schedules.id"), index=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id"))
    meal: Mapped[str] = mapped_column(String(20))
    # "HH:MM" strings in time order.
    times: Mapped[list[str]] = mapped_column(JSON)
    end_date: Mapped[date]


class AuditEvent(Base):
    """Append-only journal. It must never hold clinical content (FR-02, NFR-09)."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[Role | None] = mapped_column(_enum(Role, "audit_role"))
    action: Mapped[str] = mapped_column(String(50))
    object_type: Mapped[str | None] = mapped_column(String(50))
    object_id: Mapped[int | None]
    success: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
