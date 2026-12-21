import os
import secrets
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

# Tests that need PostgreSQL run only when TEST_DATABASE_URL points to a server.
# A separate database is created for them, so development data is never touched.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture
def database_url(monkeypatch):
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    url = make_url(TEST_DATABASE_URL)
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

    def __init__(self, client, engine, password, patient_ids):
        self.client = client
        self.engine = engine
        self.password = password
        self.patient_ids = patient_ids

    def session(self):
        return Session(self.engine)

    def sign_in(self, login, password=None):
        body = {"login": login, "password": password or self.password}
        return self.client.post("/auth/login", json=body)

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
    from app.security import hash_password

    monkeypatch.setenv("JWT_SECRET", secrets.token_hex(32))
    get_settings.cache_clear()
    command.upgrade(alembic_config, "head")
    password = secrets.token_urlsafe(12)
    password_hash = hash_password(password)
    patient_ids = {}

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
        session.commit()

    with TestClient(create_app()) as client:
        yield World(client, get_engine(), password, patient_ids)
    get_engine().dispose()
