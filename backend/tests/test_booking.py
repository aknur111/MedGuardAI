import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import models as m
from app.api.slots import LOCAL


def cancel(world, login, appointment_id):
    url = f"/appointments/{appointment_id}/cancel"
    return world.client.post(url, headers=world.headers(login))


def answer(world, appointment_id, login="patient_a", **answers):
    body = {"complaints": "Болит голова"} | answers
    url = f"/appointments/{appointment_id}/questionnaire"
    return world.client.post(url, json=body, headers=world.headers(login))


def register(world):
    body = {
        "login": "newcomer",
        "password": "a-long-test-password",
        "full_name": "Новый Пациент",
        "birth_date": "2000-01-01",
        "sex": "m",
        "phone": "+77015550011",
    }
    created = world.client.post("/auth/register", json=body).json()
    return created["patient_id"], world.bearer(created["access_token"])


def test_booking_a_slot_takes_it_and_shows_in_both_lists(world):
    slot = world.add_slot(hours=24)

    response = world.book("patient_a", slot)

    assert response.status_code == 201 and response.json()["status"] == "booked"
    mine = world.client.get("/appointments/mine", headers=world.headers("patient_a")).json()
    assert [a["id"] for a in mine] == [response.json()["id"]]
    assert world.book("patient_b", slot).status_code == 409


def test_two_parallel_attempts_on_one_slot_give_exactly_one_booking(world):
    callers = [world.headers("patient_a"), world.headers("patient_b")]

    for round_number in range(5):
        url = f"/slots/{world.add_slot(hours=24 + 2 * round_number)}/book"
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(
                pool.map(lambda h, u=url: world.client.post(u, headers=h).status_code, callers)
            )
        assert sorted(codes) == [201, 409]

    with world.session() as session:
        assert session.scalar(select(func.count()).select_from(m.Appointment)) == 5


def test_parallel_requests_for_overlapping_slots_of_one_patient_give_exactly_one_booking(world):
    headers = world.headers("patient_a")
    rounds = 6

    for number in range(rounds):
        # two different doctors, 12 minutes apart, so that the half hours overlap
        slots = [
            world.add_slot("doctor_a", hours=24 + 3 * number),
            world.add_slot("doctor_b", hours=24 + 3 * number + 0.2),
        ]
        start = threading.Barrier(2)
        codes = []

        def send(slot_id, start=start, codes=codes):
            start.wait()
            response = world.client.post(f"/slots/{slot_id}/book", headers=headers)
            codes.append(response.status_code)

        threads = [threading.Thread(target=send, args=(slot,)) for slot in slots]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert sorted(codes) == [201, 409]

    with world.session() as session:
        booked = session.scalar(
            select(func.count())
            .select_from(m.Appointment)
            .where(m.Appointment.status == m.AppointmentStatus.BOOKED)
        )
    assert booked == rounds


def test_one_patient_cannot_hold_two_bookings_at_the_same_time(world):
    first = world.add_slot("doctor_a", hours=24)
    second = world.add_slot("doctor_b", hours=24.2)

    assert world.book("patient_a", first).status_code == 201
    assert world.book("patient_a", second).status_code == 409


@pytest.mark.parametrize("hours", [-1, -30])
def test_a_past_slot_cannot_be_booked(world, hours):
    assert world.book("patient_a", world.add_slot(hours=hours)).status_code == 409


def test_an_account_without_a_profile_is_told_to_create_it(world):
    with world.session() as session:
        patient = session.get(m.Patient, world.patient_ids["a"])
        patient.user_id = None
        session.commit()

    response = world.book("patient_a", world.add_slot())

    assert response.status_code == 409 and "profile" in response.json()["detail"]


@pytest.mark.parametrize("who", ["patient_a", "doctor_a"])
def test_cancelling_releases_the_slot(world, who):
    slot = world.add_slot()
    appointment = world.book("patient_a", slot).json()

    response = cancel(world, who, appointment["id"])

    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    free = world.client.get("/slots/free", headers=world.headers("patient_b")).json()
    assert [s["id"] for s in free] == [slot]
    assert world.book("patient_b", slot).status_code == 201
    assert cancel(world, who, appointment["id"]).status_code == 409


@pytest.mark.parametrize("who", ["patient_b", "doctor_b", "admin"])
def test_others_cannot_cancel_a_booking(world, who):
    appointment = world.book("patient_a", world.add_slot()).json()

    assert cancel(world, who, appointment["id"]).status_code == 403


def test_after_booking_the_doctors_of_that_clinic_can_open_the_record(world):
    patient_id, headers = register(world)
    url = f"/patients/{patient_id}"
    doctor_a, doctor_b = world.headers("doctor_a"), world.headers("doctor_b")
    assert world.client.get(url, headers=doctor_a).status_code == 403

    appointment = world.client.post(f"/slots/{world.add_slot()}/book", headers=headers).json()

    assert world.client.get(url, headers=doctor_a).status_code == 200
    assert world.client.get(url + "/history", headers=doctor_a).status_code == 200
    assert world.client.get(url, headers=doctor_b).status_code == 403
    colleague = world.headers(world.add_colleague())
    assert world.client.get(url, headers=colleague).status_code == 200

    world.client.post(f"/appointments/{appointment['id']}/cancel", headers=headers)
    assert world.client.get(url, headers=doctor_a).status_code == 403


def test_the_doctor_sees_the_own_booked_slots_of_a_day_and_a_week_in_order(world):
    tomorrow = (datetime.now(LOCAL) + timedelta(days=1)).replace(
        hour=9, minute=0, second=0, microsecond=0
    )

    def hours_until(moment):
        return (moment - datetime.now(LOCAL)).total_seconds() / 3600

    late = world.add_slot(hours=hours_until(tomorrow + timedelta(hours=3)))
    early = world.add_slot(hours=hours_until(tomorrow))
    other_day = world.add_slot(hours=hours_until(tomorrow + timedelta(days=3)))
    foreign = world.add_slot("doctor_b", hours=hours_until(tomorrow + timedelta(hours=5)))
    world.add_slot(hours=hours_until(tomorrow + timedelta(hours=1)))  # nobody books it
    ids = [world.book("patient_a", s).json()["id"] for s in (late, early, other_day, foreign)]
    headers = world.headers("doctor_a")
    day = tomorrow.date().isoformat()

    one_day = world.client.get("/appointments", params={"day": day}, headers=headers).json()
    week = world.client.get("/appointments", params={"day": day, "days": 7}, headers=headers).json()

    assert [a["id"] for a in one_day] == [ids[1], ids[0]]
    assert [a["id"] for a in week] == [ids[1], ids[0], ids[2]]
    assert one_day[0]["patient_id"] == world.patient_ids["a"]
    assert one_day[0]["patient"] == "Patient a"


def test_the_answers_appear_in_the_visit_record_as_patient_reported(world):
    appointment = world.book("patient_a", world.add_slot()).json()
    sent = answer(world, appointment["id"], since="с понедельника")
    assert sent.status_code == 201 and sent.json()["source"] == "patient_reported"
    headers = world.headers("doctor_a")

    visit = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        json={"note": "Приём", "appointment_id": appointment["id"]},
        headers=headers,
    ).json()

    [item] = visit["questionnaire"]
    assert item["source"] == "patient_reported" and item["recorded_at"]
    assert "Жалобы: Болит голова" in item["details"]
    assert "С какого времени: с понедельника" in item["details"]


def test_a_second_answer_replaces_the_first_and_the_doctor_can_discard_it(world):
    appointment = world.book("patient_a", world.add_slot()).json()
    answer(world, appointment["id"])
    second = answer(world, appointment["id"], complaints="Кашель").json()
    headers = world.headers("doctor_a")
    visit = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        json={"note": "Приём", "appointment_id": appointment["id"]},
        headers=headers,
    ).json()
    assert [q["id"] for q in visit["questionnaire"]] == [second["entry_id"]]

    world.client.post(
        f"/history/{second['entry_id']}/review", json={"verdict": "reject"}, headers=headers
    )

    again = world.client.get(f"/visits/{visit['id']}", headers=headers).json()
    assert again["questionnaire"] == []


def test_a_corrected_answer_stays_with_the_appointment(world):
    appointment = world.book("patient_a", world.add_slot()).json()
    first = answer(world, appointment["id"]).json()
    headers = world.headers("doctor_a")
    corrected = {"kind": "note", "title": "Анкета", "details": "Мигрень"}

    world.client.post(
        f"/history/{first['entry_id']}/review",
        json={"verdict": "correct", "entry": corrected},
        headers=headers,
    )

    assert answer(world, appointment["id"]).status_code == 409  # already reviewed
    visit = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        json={"note": "Приём", "appointment_id": appointment["id"]},
        headers=headers,
    ).json()
    assert [q["details"] for q in visit["questionnaire"]] == ["Мигрень"]


def test_the_questionnaire_is_only_for_the_own_booked_future_appointment(world):
    appointment = world.book("patient_a", world.add_slot()).json()

    assert answer(world, appointment["id"], login="patient_b").status_code == 403
    assert answer(world, appointment["id"], login="doctor_a").status_code == 403
    assert answer(world, appointment["id"], complaints="  ").status_code == 422
    cancel(world, "patient_a", appointment["id"])
    assert answer(world, appointment["id"]).status_code == 409


def test_booking_and_cancelling_are_journalled(world):
    appointment = world.book("patient_a", world.add_slot()).json()
    answer(world, appointment["id"])
    cancel(world, "patient_a", appointment["id"])

    with world.session() as session:
        events = session.scalars(
            select(m.AuditEvent).where(m.AuditEvent.action != "sign_in").order_by(m.AuditEvent.id)
        ).all()
    assert [(e.action, e.role) for e in events] == [
        ("book", "patient"),
        ("questionnaire", "patient"),
        ("cancel_booking", "patient"),
    ]
