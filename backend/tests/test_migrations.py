from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app import models as m


@pytest.fixture
def engine(database_url, alembic_config):
    command.upgrade(alembic_config, "head")
    engine = create_engine(database_url)
    yield engine
    engine.dispose()


def test_upgrade_matches_models_and_downgrade_removes_tables(engine, alembic_config):
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), m.Base.metadata) == []

    command.downgrade(alembic_config, "base")

    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(alembic_config, "head")


def test_a_slot_cannot_be_booked_twice(engine):
    start = datetime(2027, 1, 11, 9, 0, tzinfo=UTC)
    with Session(engine) as session:
        clinic = m.Clinic(name="Test clinic", city="Astana")
        user = m.User(login="d1", password_hash="x", role=m.Role.DOCTOR)
        patient = m.Patient(full_name="Test Patient", birth_date=start.date(), sex="f")
        session.add_all([clinic, user, patient])
        session.flush()
        doctor = m.Doctor(
            user_id=user.id, clinic_id=clinic.id, full_name="Test Doctor", specialty="therapist"
        )
        session.add(doctor)
        session.flush()
        slot = m.Slot(doctor_id=doctor.id, starts_at=start, ends_at=start + timedelta(minutes=30))
        session.add(slot)
        session.flush()
        session.add(m.Appointment(slot_id=slot.id, patient_id=patient.id))
        session.flush()

        session.add(m.Appointment(slot_id=slot.id, patient_id=patient.id))
        with pytest.raises(IntegrityError):
            session.flush()


def test_accepting_a_risk_needs_a_comment(engine):
    with Session(engine) as session:
        session.add(m.Decision(alert_id=1, doctor_id=1, action=m.DecisionAction.ACCEPT_RISK))
        with pytest.raises(IntegrityError, match="accept_needs_comment"):
            session.flush()


def test_audit_events_cannot_be_changed(engine):
    with Session(engine) as session:
        event = m.AuditEvent(action="login")
        session.add(event)
        session.commit()

        event.action = "edited"
        with pytest.raises(DBAPIError, match="append-only"):
            session.commit()
