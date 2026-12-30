import os
import secrets
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data"))

import catalog  # noqa: E402
from db_guard import UnsafeTestDatabase, check_test_database  # noqa: E402

# Tests that need PostgreSQL run only when TEST_DATABASE_URL points to a server.
# A separate database is created for them, so development data is never touched.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")

# NFR-17: the least coverage of app/engine and app/scheduling.py, in percent.
MINIMUM_COVERAGE = 70


def pytest_configure(config):
    """In CI a coverage below the limit fails the run.

    GitHub Actions sets CI=true. On a laptop the report is only shown, because a run of
    a single test file covers less than the whole suite.
    """
    coverage = config.pluginmanager.getplugin("_cov")
    if os.environ.get("CI") == "true" and coverage is not None:
        coverage.options.cov_fail_under = MINIMUM_COVERAGE


def _checked_test_url() -> str:
    """The test database URL, after making sure that dropping it is safe."""
    try:
        check_test_database(TEST_DATABASE_URL, os.environ.get("DATABASE_URL", ""))
    except UnsafeTestDatabase as error:
        pytest.fail(str(error), pytrace=False)
    return TEST_DATABASE_URL


@pytest.fixture(scope="session", autouse=True)
def _remove_test_database_at_the_end():
    """The databases of the tests do not outlive the run."""
    yield
    if TEST_DATABASE_URL:
        url = make_url(_checked_test_url())
        admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def database_url(monkeypatch):
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    url = make_url(_checked_test_url())
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    from app.config import get_settings
    from app.db import get_engine

    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield TEST_DATABASE_URL
    get_engine.cache_clear()
    get_settings.cache_clear()


@pytest.fixture
def alembic_config():
    return Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))


class World:
    """Two clinics, one doctor and one patient in each, and an administrator."""

    def __init__(self, client, engine, password, patient_ids, drug_ids):
        self.client = client
        self.engine = engine
        self.password = password
        self.patient_ids = patient_ids
        self.drug_ids = drug_ids

    def session(self):
        return Session(self.engine)

    def sign_in(self, login, password=None):
        body = {"login": login, "password": password or self.password}
        return self.client.post("/auth/login", json=body)

    def add_entry(
        self,
        letter,
        kind,
        title,
        ingredient=None,
        code=None,
        status="active",
        source="doctor_confirmed",
    ):
        """Put an entry into the chart of patient A or B."""
        from app import models as m

        with self.session() as session:
            drug_id = self.drug_ids[ingredient] if ingredient else None
            entry = m.HistoryEntry(
                patient_id=self.patient_ids[letter],
                kind=m.EntryKind(kind),
                title=title,
                code=code,
                drug_id=drug_id,
                source=m.EntrySource(source),
                status=m.EntryStatus(status),
            )
            session.add(entry)
            session.commit()
            return entry.id

    def add_slot(self, doctor="doctor_a", hours=24.0, minutes=30):
        """A published slot, `hours` from now (negative for a past one)."""
        from app import models as m

        with self.session() as session:
            doctor_id = session.scalar(
                select(m.Doctor.id).join(m.User).where(m.User.login == doctor)
            )
            start = datetime.now(UTC) + timedelta(hours=hours)
            slot = m.Slot(
                doctor_id=doctor_id, starts_at=start, ends_at=start + timedelta(minutes=minutes)
            )
            session.add(slot)
            session.commit()
            return slot.id

    def book(self, login, slot_id):
        return self.client.post(f"/slots/{slot_id}/book", headers=self.headers(login))

    def add_colleague(self, login="doctor_a2"):
        """A second doctor in the clinic of patient A."""
        from app import models as m

        with self.session() as session:
            clinic_id = session.get(m.Patient, self.patient_ids["a"]).clinic_id
            user = m.User(
                login=login,
                password_hash=session.scalar(select(m.User.password_hash).limit(1)),
                role=m.Role.DOCTOR,
            )
            session.add(user)
            session.flush()
            session.add(
                m.Doctor(
                    user_id=user.id,
                    clinic_id=clinic_id,
                    full_name=login,
                    specialty="Therapist",
                )
            )
            session.commit()
        return login

    def propose(self, login, letter, ingredient, dose_mg=500, times=3, days=5, **extra):
        body = {
            "drug_id": self.drug_ids[ingredient],
            "dose_mg": dose_mg,
            "times_per_day": times,
            "duration_days": days,
            **extra,
        }
        url = f"/patients/{self.patient_ids[letter]}/prescriptions"
        return self.client.post(url, json=body, headers=self.headers(login))

    @staticmethod
    def bearer(token):
        return {"Authorization": f"Bearer {token}"}

    def headers(self, login):
        return self.bearer(self.sign_in(login).json()["access_token"])


@pytest.fixture
def world(database_url, alembic_config, monkeypatch):
    from app import models as m
    from app.config import get_settings
    from app.db import get_engine
    from app.main import create_app
    from app.safety_data import seed_curated
    from app.security import hash_password

    monkeypatch.setenv("JWT_SECRET", secrets.token_hex(32))
    get_settings.cache_clear()
    command.upgrade(alembic_config, "head")
    password = secrets.token_urlsafe(12)
    password_hash = hash_password(password)
    patient_ids = {}
    drug_ids = {}

    with Session(get_engine()) as session:

        def user(login, role):
            account = m.User(login=login, password_hash=password_hash, role=role)
            session.add(account)
            session.flush()
            return account

        user("admin", m.Role.ADMINISTRATOR)
        for letter in "ab":
            clinic = m.Clinic(name=f"Clinic {letter}", city="Astana")
            session.add(clinic)
            session.flush()
            doctor = user(f"doctor_{letter}", m.Role.DOCTOR)
            session.add(
                m.Doctor(
                    user_id=doctor.id,
                    clinic_id=clinic.id,
                    full_name=f"Doctor {letter}",
                    specialty="Therapist",
                )
            )
            patient = m.Patient(
                user_id=user(f"patient_{letter}", m.Role.PATIENT).id,
                clinic_id=clinic.id,
                full_name=f"Patient {letter}",
                birth_date=date(2000, 1, 1),
                sex="f",
            )
            session.add(patient)
            session.flush()
            patient_ids[letter] = patient.id
        for ingredient, (drug_class, _) in catalog.DRUGS.items():
            drug = m.Drug(ingredient=ingredient, drug_class=drug_class)
            session.add(drug)
            session.flush()
            drug_ids[ingredient] = drug.id
        seed_curated(session)
        session.commit()

    from app import extraction
    from app.api.extraction import get_chat

    def no_model(system, prompt, schema):
        raise extraction.ModelUnavailable("No language model in the tests")

    from app.api.explanations import Models, get_models

    def no_embeddings(texts):
        raise extraction.ModelUnavailable("No embedding model in the tests")

    app = create_app()
    # Tests never reach a real model; a test that needs answers sets its own fake.
    app.dependency_overrides[get_chat] = lambda: no_model
    app.dependency_overrides[get_models] = lambda: Models(no_model, no_embeddings, "none")
    with TestClient(app) as client:
        yield World(client, get_engine(), password, patient_ids, drug_ids)
    get_engine().dispose()
