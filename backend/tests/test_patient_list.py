"""The doctor's patient list (MED-41, FR-13) and the history at the appointment (FR-06)."""

from __future__ import annotations

import random
import time
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m


def patient_list(world, login="doctor_a", **params):
    response = world.client.get("/patients", params=params, headers=world.headers(login))
    assert response.status_code == 200, response.text
    return response.json()


def add_patient(world, full_name, clinic_letter="a"):
    with world.session() as session:
        clinic_id = session.get(m.Patient, world.patient_ids[clinic_letter]).clinic_id
        patient = m.Patient(
            clinic_id=clinic_id, full_name=full_name, birth_date=date(1980, 5, 1), sex="m"
        )
        session.add(patient)
        session.commit()
        return patient.id


def statuses(body):
    return {item["full_name"]: item["status"] for item in body["items"]}


# ---------------------------------------------------------------- who is listed


def test_a_doctor_sees_only_the_patients_of_the_own_clinic(world):
    assert [item["id"] for item in patient_list(world)["items"]] == [world.patient_ids["a"]]
    assert [item["id"] for item in patient_list(world, "doctor_b")["items"]] == [
        world.patient_ids["b"]
    ]


def test_a_patient_who_booked_in_the_clinic_is_listed_until_the_booking_is_cancelled(world):
    slot = world.add_slot("doctor_a", hours=48)
    appointment = world.book("patient_b", slot).json()

    listed = patient_list(world)
    assert world.patient_ids["b"] in [item["id"] for item in listed["items"]]
    entry = next(i for i in listed["items"] if i["id"] == world.patient_ids["b"])
    assert entry["next_appointment"] is not None

    world.client.post(
        f"/appointments/{appointment['id']}/cancel", headers=world.headers("patient_b")
    )
    assert world.patient_ids["b"] not in [item["id"] for item in patient_list(world)["items"]]


def test_patients_and_administrators_have_no_list(world):
    for login in ("patient_a", "admin"):
        response = world.client.get("/patients", headers=world.headers(login))
        assert response.status_code == 403


# ---------------------------------------------------------------- search


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("семенов", ["Семёнов Арман"]),  # case and ё do not matter
        ("СЕМЁН", ["Семёнов Арман"]),
        ("арман", ["Ахметов Арман", "Семёнов Арман"]),
        ("арман ахм", ["Ахметов Арман"]),  # every word must match
        ("100%", []),  # wildcards are taken literally
        ("Жоқ", []),
    ],
)
def test_search_by_name(world, query, expected):
    add_patient(world, "Семёнов Арман")
    add_patient(world, "Ахметов Арман")
    add_patient(world, "Ахметова Дана", clinic_letter="b")

    body = patient_list(world, q=query)

    assert [item["full_name"] for item in body["items"]] == expected
    assert body["total"] == len(expected)


# ---------------------------------------------------------------- status


def test_status_follows_alerts_decisions_and_reported_entries(world):
    names = {}
    for name in ("Critical Open", "Critical Accepted", "Critical Changed", "Review", "Reported"):
        names[name] = add_patient(world, name)
    world.patient_ids.update({name: pid for name, pid in names.items()})

    def prescribe(letter, ingredient, dose=400, times=3):
        return world.propose("doctor_a", letter, ingredient, dose, times).json()

    for name in ("Critical Open", "Critical Accepted", "Critical Changed"):
        world.add_entry(name, "medication", "Варфарин", "warfarin")
    alerts = {
        name: prescribe(name, "ibuprofen")["alerts"]
        for name in ("Critical Open", "Critical Accepted", "Critical Changed")
    }
    assert all(a[0]["level"] == "critical" for a in alerts.values())

    def decide(name, action, comment=None):
        body = {"action": action} | ({"comment": comment} if comment else {})
        response = world.client.post(
            f"/alerts/{alerts[name][0]['id']}/decision",
            json=body,
            headers=world.headers("doctor_a"),
        )
        assert response.status_code == 201, response.text

    decide("Critical Accepted", "accept_risk", "Benefit outweighs the risk")
    decide("Critical Changed", "change")

    world.add_entry("Review", "medication", "Сертралин", "sertraline")
    review = prescribe("Review", "ibuprofen")["alerts"]
    assert {a["level"] for a in review} == {"review"}

    world.add_entry("Reported", "allergy", "Пенициллин", source="patient_reported")

    body = patient_list(world)

    assert statuses(body) == {
        "Critical Accepted": "risk",
        "Critical Open": "risk",
        "Review": "to_check",
        "Reported": "to_check",
        "Critical Changed": "normal",
        "Patient a": "normal",
    }
    # Risk first, then to check, then the rest, each by name.
    assert [item["full_name"] for item in body["items"]] == [
        "Critical Accepted",
        "Critical Open",
        "Reported",
        "Review",
        "Critical Changed",
        "Patient a",
    ]
    assert [i["full_name"] for i in patient_list(world, status="to_check")["items"]] == [
        "Reported",
        "Review",
    ]
    assert patient_list(world, status="risk")["total"] == 2


def test_a_confirmed_patient_entry_no_longer_needs_checking(world):
    # Mapped to a substance, so only the confirmation is missing.
    entry = world.add_entry(
        "a", "allergy", "Амоксициллин", "amoxicillin", source="patient_reported"
    )
    assert statuses(patient_list(world))["Patient a"] == "to_check"

    response = world.client.post(
        f"/history/{entry}/review", json={"verdict": "confirm"}, headers=world.headers("doctor_a")
    )
    assert response.status_code in (200, 201), response.text

    assert statuses(patient_list(world))["Patient a"] == "normal"


@pytest.mark.parametrize(
    ("kind", "title", "ingredient", "code"),
    [
        ("medication", "Найз 100 мг", None, None),  # medicine not mapped to a substance
        ("allergy", "на Найз", None, None),  # allergy not mapped
        ("condition", "Гипертония", None, None),  # diagnosis without an ICD-10 code
        ("condition", "Гипертония", None, " "),
    ],
)
def test_a_chart_the_check_cannot_fully_read_is_to_check(world, kind, title, ingredient, code):
    world.add_entry("a", kind, title, ingredient, code=code)

    assert statuses(patient_list(world))["Patient a"] == "to_check"


def test_mapped_entries_and_coded_diagnoses_keep_the_patient_normal(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    world.add_entry("a", "condition", "Гипертония", code="I10")
    world.add_entry("a", "medication", "Найз", status="withdrawn")  # no longer counts

    assert statuses(patient_list(world))["Patient a"] == "normal"


def test_a_prescription_checked_with_missing_data_is_to_check(world):
    response = world.propose("doctor_a", "a", "ibuprofen", 400, 3)
    assert response.status_code == 201, response.text
    with world.session() as session:
        prescription = session.get(m.Prescription, response.json()["id"])
        prescription.check_summary = "insufficient_data"
        prescription.check_gaps = ["The allergy list is empty"]
        session.commit()

    assert statuses(patient_list(world))["Patient a"] == "to_check"


def test_a_cancelled_prescription_no_longer_keeps_the_patient_at_risk(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    world.add_entry("a", "medication", "Сертралин", "sertraline")
    alerts = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()["alerts"]
    assert {a["level"] for a in alerts} >= {"critical", "review"}
    assert statuses(patient_list(world))["Patient a"] == "risk"

    response = world.client.post(
        f"/alerts/{alerts[0]['id']}/decision",
        json={"action": "cancel"},
        headers=world.headers("doctor_a"),
    )
    assert response.status_code == 201, response.text

    assert statuses(patient_list(world))["Patient a"] == "normal"


def test_an_unknown_status_is_refused(world):
    response = world.client.get(
        "/patients", params={"status": "urgent"}, headers=world.headers("doctor_a")
    )
    assert response.status_code == 422


# ---------------------------------------------------------------- journal and paging


def test_the_list_is_journalled_once_without_patient_ids(world):
    patient_list(world)

    with world.session() as session:
        events = session.scalars(select(m.AuditEvent)).all()
    listed = [e for e in events if e.action == "list_patients"]
    assert [(e.role, e.object_type, e.object_id) for e in listed] == [("doctor", None, None)]
    assert not [e for e in events if e.action == "open_record"]


def test_paging(world):
    for i in range(5):
        add_patient(world, f"Пациент {i}")

    first = patient_list(world, limit=2)
    second = patient_list(world, limit=2, offset=2)

    assert first["total"] == second["total"] == 6
    assert len(first["items"]) == len(second["items"]) == 2
    assert not {i["id"] for i in first["items"]} & {i["id"] for i in second["items"]}


def test_search_and_filter_take_under_a_second_for_10000_patients(world):
    rng = random.Random(41)
    with world.session() as session:
        clinic_id = session.get(m.Patient, world.patient_ids["a"]).clinic_id
        session.execute(
            m.Patient.__table__.insert(),
            [
                {
                    "clinic_id": clinic_id,
                    "full_name": f"Пациент {rng.randrange(10**9):09d}",
                    "birth_date": date(1990, 1, 1),
                    "sex": "f",
                }
                for _ in range(10_000)
            ],
        )
        session.commit()
    add_patient(world, "Искомый Пациент")
    headers = world.headers("doctor_a")

    started = time.perf_counter()
    found = world.client.get("/patients", params={"q": "искомый"}, headers=headers).json()
    search_seconds = time.perf_counter() - started
    started = time.perf_counter()
    world.client.get("/patients", params={"status": "risk"}, headers=headers)
    filter_seconds = time.perf_counter() - started

    assert [item["full_name"] for item in found["items"]] == ["Искомый Пациент"]
    assert search_seconds < 1.0 and filter_seconds < 1.0, (search_seconds, filter_seconds)


# ---------------------------------------------------------------- FR-06 on synthetic data


def test_history_of_ten_random_synthetic_patients_is_complete_with_source_labels(
    database_url, alembic_config, monkeypatch
):
    """FR-06 acceptance: all stored entries are shown with their source; opening is journalled."""
    import secrets

    from fastapi.testclient import TestClient
    from test_generator import generate

    from app.config import get_settings
    from app.main import create_app
    from app.security import hash_password

    monkeypatch.setenv("JWT_SECRET", secrets.token_hex(32))
    get_settings.cache_clear()
    engine = generate(database_url, alembic_config, seed=41, patients=60)
    password = "synthetic-password"
    with engine.begin() as connection:
        connection.execute(m.User.__table__.update().values(password_hash=hash_password(password)))

    with Session(engine) as session:
        chosen = random.Random(6).sample(
            session.scalars(select(m.Patient).where(m.Patient.clinic_id.is_not(None))).all(), 10
        )
        doctor_of = {
            p.id: session.scalar(
                select(m.User.login)
                .join(m.Doctor, m.Doctor.user_id == m.User.id)
                .where(m.Doctor.clinic_id == p.clinic_id)
                .order_by(m.User.id)
                .limit(1)
            )
            for p in chosen
        }
        stored = {
            p.id: {
                (e.id, e.source.value)
                for e in session.scalars(
                    select(m.HistoryEntry).where(m.HistoryEntry.patient_id == p.id)
                )
            }
            for p in chosen
        }

    with TestClient(create_app()) as client:
        for patient in chosen:
            token = client.post(
                "/auth/login", json={"login": doctor_of[patient.id], "password": password}
            ).json()["access_token"]
            response = client.get(
                f"/patients/{patient.id}/history", headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == 200
            shown = {(item["id"], item["source"]) for item in response.json()}
            assert shown == stored[patient.id]

    with Session(engine) as session:
        opened = session.scalars(
            select(m.AuditEvent.object_id).where(m.AuditEvent.action == "open_record")
        ).all()
    assert sorted(opened) == sorted(p.id for p in chosen)
    assert sum(len(entries) for entries in stored.values()) > 10  # the sample is not empty
    engine.dispose()
