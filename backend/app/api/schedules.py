"""Intake schedules: draft, edit and approval by the doctor (UC-20, FR-33 to FR-35, FR-45).

Before approval the whole regimen is checked again, each medicine against the chart and
against the other medicines the patient will take at the same time. New findings are
stored as alerts of the prescriptions, so the doctor answers them like any other alert.
"""

import re
from dataclasses import replace
from datetime import UTC, date, datetime

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, schedule_pdf, scheduling
from app.api.appointments import PatientUser
from app.api.deps import SessionDep
from app.api.patients import AccessiblePatient, ClinicalUser, accessible_patient
from app.api.prescriptions import DoctorUser, alert_row
from app.api.slots import LOCAL
from app.engine.engine import run_checks
from app.engine.types import Proposal
from app.models import (
    Alert,
    Clinic,
    Decision,
    DecisionAction,
    Doctor,
    Drug,
    DrugName,
    Patient,
    Prescription,
    Role,
    Rule,
    Schedule,
    ScheduleItem,
    ScheduleStatus,
    Severity,
    User,
)
from app.safety_data import load_knowledge, medicine_of, patient_facts

router = APIRouter(tags=["schedule"])


class ScheduleIn(BaseModel):
    prescription_ids: list[int] = Field(min_length=1, max_length=20)
    start_date: date
    # Meal relation chosen by the doctor, where the prescription's text is not enough.
    relations: dict[int, scheduling.Meal] = {}

    @field_validator("prescription_ids")
    @classmethod
    def no_prescription_twice(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("A prescription is listed twice")
        return value


class TimesIn(BaseModel):
    item_id: int
    times: list[str] = Field(min_length=1, max_length=24)


class ItemOut(BaseModel):
    id: int
    prescription_id: int
    drug: str
    dose_mg: float
    meal: scheduling.Meal
    times: list[str]
    start_date: date
    end_date: date


class BlockingAlertOut(BaseModel):
    """A critical alert whose risk nobody has accepted; it keeps the schedule a draft."""

    id: int
    prescription_id: int
    rule_code: str
    drug: str
    conflicting: str
    mechanism: str
    recommendation: str


class ScheduleOut(BaseModel):
    id: int
    patient_id: int
    status: ScheduleStatus
    start_date: date
    approved_at: datetime | None
    items: list[ItemOut]
    blocking_alerts: list[BlockingAlertOut]


def _doctor(session: Session, user: User) -> Doctor:
    return session.scalar(select(Doctor).where(Doctor.user_id == user.id))


def _drug_name(session: Session, prescription: Prescription) -> str:
    return session.get(Drug, prescription.drug_id).ingredient


def _alerts_with_decisions(session: Session, prescription_ids: list[int]):
    return session.execute(
        select(Alert, Decision.action)
        .outerjoin(Decision, Decision.alert_id == Alert.id)
        .where(Alert.prescription_id.in_(prescription_ids))
        .order_by(Alert.id)
    ).all()


def _refuse_withdrawn(session: Session, prescription_ids: list[int]) -> None:
    withdrawn = {DecisionAction.CHANGE, DecisionAction.CANCEL}
    if any(action in withdrawn for _, action in _alerts_with_decisions(session, prescription_ids)):
        raise HTTPException(409, "A prescription of this schedule was changed or cancelled")


def _blocking(session: Session, prescriptions: list[Prescription]) -> list[BlockingAlertOut]:
    names = {p.id: _drug_name(session, p) for p in prescriptions}
    return [
        BlockingAlertOut(
            id=alert.id,
            prescription_id=alert.prescription_id,
            rule_code=alert.rule_code,
            drug=names[alert.prescription_id],
            conflicting=alert.conflicting_item,
            mechanism=alert.mechanism,
            recommendation=alert.recommendation,
        )
        for alert, action in _alerts_with_decisions(session, list(names))
        if alert.severity == Severity.CRITICAL and action != DecisionAction.ACCEPT_RISK
    ]


def _other_approved(
    session: Session, patient_id: int, doctor_id: int, start: date, end: date
) -> list:
    """Medicines of other doctors' approved schedules that run while the new regimen does.

    Both ends count: a schedule that starts after the new regimen has ended, or ended
    before it starts, takes no medicine at the same time.
    """
    return list(
        session.scalars(
            select(Prescription)
            .join(ScheduleItem, ScheduleItem.prescription_id == Prescription.id)
            .join(Schedule, Schedule.id == ScheduleItem.schedule_id)
            .where(
                Schedule.patient_id == patient_id,
                Schedule.doctor_id != doctor_id,
                Schedule.status == ScheduleStatus.APPROVED,
                Schedule.start_date <= end,
                ScheduleItem.end_date >= start,
            )
        )
    )


def check_regimen(session: Session, schedule: Schedule, prescriptions: list[Prescription]) -> int:
    """Check the final regimen again and store the findings not recorded yet."""
    knowledge = load_knowledge(session)
    chart = patient_facts(session, schedule.patient_id, date.today())
    in_chart = {medicine.ingredients for medicine in chart.medicines}
    end = max(item.end_date for item in _items(session, schedule))
    others = _other_approved(
        session, schedule.patient_id, schedule.doctor_id, schedule.start_date, end
    )
    names = {p.id: _drug_name(session, p) for p in prescriptions}
    # One conflict between two medicines is one alert, from whichever side it was seen.
    recorded = {
        (alert.rule_code, frozenset({names[alert.prescription_id], alert.conflicting_item}))
        for alert, _ in _alerts_with_decisions(session, list(names))
    }
    rule_ids = dict(session.execute(select(Rule.code, Rule.id)).all())

    added = 0
    for prescription in prescriptions:
        drug = session.get(Drug, prescription.drug_id)
        taken_with = [
            medicine_of(session.get(Drug, other.drug_id))
            for other in [*prescriptions, *others]
            if other.id != prescription.id
        ]
        facts = replace(
            chart,
            medicines=chart.medicines
            + tuple(m for m in taken_with if m.ingredients not in in_chart),
        )
        proposal = Proposal(medicine_of(drug), prescription.dose_mg, prescription.times_per_day)
        for finding in run_checks(facts, proposal, knowledge).findings:
            key = (finding.rule_code, frozenset({finding.proposed, finding.conflicting}))
            if key not in recorded:
                recorded.add(key)
                session.add(alert_row(prescription.id, finding, rule_ids.get(finding.rule_code)))
                added += 1
    session.flush()
    return added


def _items(session: Session, schedule: Schedule) -> list[ScheduleItem]:
    query = select(ScheduleItem).where(ScheduleItem.schedule_id == schedule.id)
    return list(session.scalars(query.order_by(ScheduleItem.id)))


def _prescriptions(session: Session, schedule: Schedule) -> list[Prescription]:
    return [session.get(Prescription, item.prescription_id) for item in _items(session, schedule)]


def _schedule_out(session: Session, schedule: Schedule, *, with_alerts: bool = True) -> ScheduleOut:
    items = []
    for item in _items(session, schedule):
        prescription = session.get(Prescription, item.prescription_id)
        items.append(
            ItemOut(
                id=item.id,
                prescription_id=prescription.id,
                drug=_drug_name(session, prescription),
                dose_mg=prescription.dose_mg,
                meal=item.meal,
                times=item.times,
                start_date=schedule.start_date,
                end_date=item.end_date,
            )
        )
    return ScheduleOut(
        id=schedule.id,
        patient_id=schedule.patient_id,
        status=schedule.status,
        start_date=schedule.start_date,
        approved_at=schedule.approved_at,
        items=items,
        # A later check can add an alert to a prescription of an approved schedule.
        blocking_alerts=_blocking(session, _prescriptions(session, schedule))
        if with_alerts
        else [],
    )


def _own_draft(session: Session, schedule_id: int, user: User) -> Schedule:
    schedule = session.get(Schedule, schedule_id, with_for_update=True)
    if schedule is None or schedule.doctor_id != _doctor(session, user).id:
        raise HTTPException(403, "No access to this schedule")  # also for a missing one
    accessible_patient(schedule.patient_id, user, session)
    if schedule.status != ScheduleStatus.DRAFT:
        raise HTTPException(409, "Only a draft can be changed or approved")
    return schedule


@router.post("/patients/{patient_id}/schedules", response_model=ScheduleOut, status_code=201)
def create_schedule(
    body: ScheduleIn, patient: AccessiblePatient, user: DoctorUser, session: SessionDep
) -> ScheduleOut:
    """Build a draft from the doctor's own prescriptions for this patient."""
    doctor = _doctor(session, user)
    found = {
        p.id: p
        for p in session.scalars(
            select(Prescription).where(
                Prescription.id.in_(body.prescription_ids),
                Prescription.patient_id == patient.id,
                Prescription.doctor_id == doctor.id,
            )
        )
    }
    if len(found) != len(body.prescription_ids):
        raise HTTPException(422, "Only your own prescriptions for this patient can be scheduled")
    _refuse_withdrawn(session, body.prescription_ids)

    schedule = Schedule(patient_id=patient.id, doctor_id=doctor.id, start_date=body.start_date)
    session.add(schedule)
    session.flush()
    for prescription_id in body.prescription_ids:
        prescription = found[prescription_id]
        meal = body.relations.get(prescription_id) or scheduling.meal_relation(
            prescription.intake_condition
        )
        if meal is None:
            raise HTTPException(
                422,
                f"Choose the meal relation: '{prescription.intake_condition}' is not understood",
            )
        item = scheduling.Item(
            _drug_name(session, prescription),
            prescription.times_per_day,
            prescription.duration_days,
            meal,
        )
        try:
            plan = scheduling.plan(item, body.start_date)
        except scheduling.ScheduleError as error:
            raise HTTPException(422, str(error)) from error
        session.add(
            ScheduleItem(
                schedule_id=schedule.id,
                prescription_id=prescription.id,
                meal=meal.value,
                times=[scheduling.format_time(minute) for minute in plan.times],
                end_date=plan.end,
            )
        )
    session.flush()
    check_regimen(session, schedule, [found[i] for i in body.prescription_ids])
    audit.record(session, user, "create_schedule", object_type="schedule", object_id=schedule.id)
    session.commit()
    return _schedule_out(session, schedule)


@router.post("/schedules/{schedule_id}/times", response_model=ScheduleOut)
def edit_times(
    schedule_id: int, body: TimesIn, user: DoctorUser, session: SessionDep
) -> ScheduleOut:
    """The doctor moves the intakes; the hard constraints still apply."""
    schedule = _own_draft(session, schedule_id, user)
    item = session.get(ScheduleItem, body.item_id)
    if item is None or item.schedule_id != schedule.id:
        raise HTTPException(422, "The item does not belong to this schedule")
    prescription = session.get(Prescription, item.prescription_id)
    rules = scheduling.Item(
        _drug_name(session, prescription),
        prescription.times_per_day,
        prescription.duration_days,
        scheduling.Meal(item.meal),
    )
    try:
        times = tuple(sorted(scheduling.parse_time(value) for value in body.times))
    except scheduling.ScheduleError as error:
        raise HTTPException(422, str(error)) from error
    problems = scheduling.violations(rules, times)
    if problems:
        raise HTTPException(422, "; ".join(problems))
    item.times = [scheduling.format_time(minute) for minute in times]
    audit.record(session, user, "edit_schedule", object_type="schedule", object_id=schedule.id)
    session.commit()
    return _schedule_out(session, schedule)


@router.post("/schedules/{schedule_id}/approve", response_model=ScheduleOut)
def approve(schedule_id: int, user: DoctorUser, session: SessionDep) -> ScheduleOut:
    """Check the final regimen again and, if nothing blocks it, show it to the patient."""
    schedule = _own_draft(session, schedule_id, user)
    prescriptions = _prescriptions(session, schedule)
    _refuse_withdrawn(session, [p.id for p in prescriptions])
    check_regimen(session, schedule, prescriptions)
    blocking = _blocking(session, prescriptions)
    if blocking:
        session.commit()  # keep the new alerts, so that they can be decided
        raise HTTPException(
            409,
            {
                "message": "Critical alerts need a decision before approval",
                "alert_ids": [alert.id for alert in blocking],
            },
        )

    # The doctor's newer schedule replaces the earlier one; other doctors' stay.
    for earlier in session.scalars(
        select(Schedule).where(
            Schedule.patient_id == schedule.patient_id,
            Schedule.doctor_id == schedule.doctor_id,
            Schedule.status == ScheduleStatus.APPROVED,
        )
    ):
        earlier.status = ScheduleStatus.SUPERSEDED
    schedule.status = ScheduleStatus.APPROVED
    schedule.approved_at = datetime.now(UTC)
    audit.record(session, user, "approve_schedule", object_type="schedule", object_id=schedule.id)
    session.commit()
    return _schedule_out(session, schedule)


# Declared before /schedules/{schedule_id}, which would read "mine" as an id.
@router.get("/schedules/mine", response_model=list[ScheduleOut])
def my_schedules(user: PatientUser, session: SessionDep) -> list[ScheduleOut]:
    """The patient's approved schedules, one per doctor, without the doctor's alerts."""
    schedules = session.scalars(
        select(Schedule)
        .join(Patient, Patient.id == Schedule.patient_id)
        .where(Patient.user_id == user.id, Schedule.status == ScheduleStatus.APPROVED)
        .order_by(Schedule.start_date, Schedule.id)
    )
    return [_schedule_out(session, schedule, with_alerts=False) for schedule in schedules]


@router.get("/schedules/{schedule_id}", response_model=ScheduleOut)
def read_schedule(schedule_id: int, user: ClinicalUser, session: SessionDep) -> ScheduleOut:
    """A patient sees the own schedule only while it is approved."""
    schedule = session.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(403, "No access to this schedule")
    accessible_patient(schedule.patient_id, user, session)
    if user.role is Role.PATIENT and schedule.status != ScheduleStatus.APPROVED:
        raise HTTPException(403, "No access to this schedule")
    return _schedule_out(session, schedule, with_alerts=user.role is Role.DOCTOR)


def _russian_name(session: Session, prescription: Prescription) -> str | None:
    """The Russian generic name of the prescribed substance; brands are not prescribed."""
    names = session.scalars(
        select(DrugName.name)
        .where(DrugName.drug_id == prescription.drug_id, DrugName.is_brand.is_(False))
        .order_by(DrugName.id)
    )
    russian = next((name for name in names if re.search("[а-яё]", name, re.IGNORECASE)), None)
    return russian and russian[0].upper() + russian[1:]


def _printed_line(session: Session, schedule: Schedule, item: ScheduleItem) -> schedule_pdf.Line:
    prescription = session.get(Prescription, item.prescription_id)
    condition = prescription.intake_condition
    ingredient = _drug_name(session, prescription)
    russian = _russian_name(session, prescription)
    return schedule_pdf.Line(
        drug=russian or ingredient,
        substance=ingredient if russian else None,
        dose_mg=prescription.dose_mg,
        meal=scheduling.Meal(item.meal),
        times=tuple(item.times),
        start=schedule.start_date,
        end=item.end_date,
        # Words the generator did not understand are kept for the patient.
        note=condition if condition and scheduling.meal_relation(condition) is None else None,
    )


@router.get(
    "/schedules/{schedule_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def export_pdf(schedule_id: int, user: DoctorUser, session: SessionDep) -> Response:
    """The prescriptions and the schedule on A4, for printing or handing over (FR-34).

    A sheet cannot be taken back from the patient, so it needs what an approval needs:
    a schedule in force, no withdrawn prescription and no open critical alert.
    """
    schedule = session.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(403, "No access to this schedule")
    patient = accessible_patient(schedule.patient_id, user, session)
    if schedule.status != ScheduleStatus.APPROVED:
        raise HTTPException(409, "Only an approved schedule can be exported")
    prescriptions = _prescriptions(session, schedule)
    _refuse_withdrawn(session, [p.id for p in prescriptions])
    if _blocking(session, prescriptions):
        raise HTTPException(409, "Critical alerts need a decision before the export")

    doctor = session.get(Doctor, schedule.doctor_id)
    clinic = session.get(Clinic, doctor.clinic_id)
    document = schedule_pdf.render(
        schedule_pdf.Sheet(
            schedule_id=schedule.id,
            clinic=clinic.name,
            city=clinic.city,
            patient_id=patient.id,
            patient=patient.full_name,
            birth_date=patient.birth_date,
            doctor=doctor.full_name,
            specialty=doctor.specialty,
            approved_on=schedule.approved_at.astimezone(LOCAL).date(),
            lines=tuple(_printed_line(session, schedule, i) for i in _items(session, schedule)),
        )
    )
    audit.record(session, user, "export_schedule", object_type="schedule", object_id=schedule.id)
    session.commit()
    return Response(
        document,
        media_type="application/pdf",
        headers={
            # No name of the patient in the file name.
            "Content-Disposition": f'attachment; filename="medguard-schedule-{schedule.id}.pdf"',
            "Cache-Control": "no-store",
        },
    )
