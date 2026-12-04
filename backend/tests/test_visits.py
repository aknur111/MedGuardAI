from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app import models as m


def visits_url(world, letter="a"):
    return f"/patients/{world.patient_ids[letter]}/visits"


def create(world, note="Жалобы на головную боль", login="doctor_a", **extra):
    body = {"note": note, **extra}
    return world.client.post(visits_url(world), json=body, headers=world.headers(login))


def test_a_saved_note_is_returned_with_the_patient_history(world):
    first = create(world, "Первый приём").json()
    second = create(world, "Повторный приём").json()

    listed = world.client.get(visits_url(world), headers=world.headers("doctor_a"))

    assert listed.status_code == 200
    assert [(v["id"], v["note"], v["version"]) for v in listed.json()] == [
        (second["id"], "Повторный приём", 1),
        (first["id"], "Первый приём", 1),
    ]
    assert listed.json()[0]["entries"] == []


def test_a_note_of_5000_characters_is_kept_whole(world):
    note = "ж" * 5000

    response = create(world, note)

    assert response.status_code == 201 and response.json()["note"] == note


@pytest.mark.parametrize("note", ["", "   \n ", "ж" * 5001])
def test_an_empty_or_too_long_note_is_rejected(world, note):
    assert create(world, note).status_code == 422


def test_an_edit_adds_a_version_and_keeps_the_earlier_text(world):
    visit = create(world, "Первый текст").json()
    url = f"/visits/{visit['id']}"

    edited = world.client.post(
        url + "/versions", json={"note": "Исправленный текст"}, headers=world.headers("doctor_a")
    )

    assert edited.status_code == 201 and edited.json()["version"] == 2
    detail = world.client.get(url, headers=world.headers("doctor_a")).json()
    assert detail["note"] == "Исправленный текст"
    assert [(v["version"], v["note"]) for v in detail["versions"]] == [
        (1, "Первый текст"),
        (2, "Исправленный текст"),
    ]


def test_a_colleague_of_the_clinic_reads_but_cannot_edit(world):
    visit = create(world).json()
    with world.session() as session:
        clinic_id = session.scalar(
            select(m.Doctor.clinic_id).join(m.User).where(m.User.login == "doctor_a")
        )
        colleague = m.User(
            login="doctor_a2",
            password_hash=session.scalar(select(m.User.password_hash).limit(1)),
            role=m.Role.DOCTOR,
        )
        session.add(colleague)
        session.flush()
        session.add(
            m.Doctor(
                user_id=colleague.id,
                clinic_id=clinic_id,
                full_name="Doctor a2",
                specialty="Therapist",
            )
        )
        session.commit()
    headers = world.headers("doctor_a2")

    assert world.client.get(f"/visits/{visit['id']}", headers=headers).status_code == 200
    response = world.client.post(
        f"/visits/{visit['id']}/versions", json={"note": "x"}, headers=headers
    )
    assert response.status_code == 403


@pytest.mark.parametrize("login", ["doctor_b", "patient_a", "admin"])
def test_others_cannot_write_or_read_visits(world, login):
    visit = create(world).json()
    headers = world.headers(login)

    assert create(world, login=login).status_code == 403
    assert world.client.get(visits_url(world), headers=headers).status_code == 403
    assert world.client.get(f"/visits/{visit['id']}", headers=headers).status_code == 403


def test_a_missing_visit_looks_like_a_forbidden_one(world):
    response = world.client.get("/visits/999999", headers=world.headers("doctor_a"))

    assert response.status_code == 403


def booking(world, letter):
    """Book a slot of doctor A for patient A or B."""
    with world.session() as session:
        doctor = session.scalar(select(m.Doctor).join(m.User).where(m.User.login == "doctor_a"))
        # one hour apart, so that the two slots of the doctor do not overlap
        start = datetime.now(UTC) + timedelta(days=1, hours="ab".index(letter))
        slot = m.Slot(doctor_id=doctor.id, starts_at=start, ends_at=start + timedelta(minutes=30))
        session.add(slot)
        session.flush()
        appointment = m.Appointment(slot_id=slot.id, patient_id=world.patient_ids[letter])
        session.add(appointment)
        session.commit()
        return appointment.id


def test_a_visit_can_be_linked_to_the_booking_of_this_patient_only(world):
    own, other = booking(world, "a"), booking(world, "b")

    assert create(world, appointment_id=other).status_code == 422
    assert create(world, appointment_id=999999).status_code == 422
    linked = create(world, appointment_id=own)
    assert linked.status_code == 201 and linked.json()["appointment_id"] == own


def test_writing_editing_and_opening_a_visit_are_journalled(world):
    visit = create(world).json()
    headers = world.headers("doctor_a")
    world.client.post(f"/visits/{visit['id']}/versions", json={"note": "x"}, headers=headers)
    world.client.get(f"/visits/{visit['id']}", headers=headers)
    world.client.get(visits_url(world), headers=headers)

    with world.session() as session:
        events = session.scalars(
            select(m.AuditEvent).where(m.AuditEvent.action != "sign_in").order_by(m.AuditEvent.id)
        ).all()
    assert [(e.action, e.object_type, e.object_id) for e in events] == [
        ("create_visit", "visit", visit["id"]),
        ("edit_visit", "visit", visit["id"]),
        ("open_record", "visit", visit["id"]),
        ("open_record", "patient", world.patient_ids["a"]),
    ]
