from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app import models as m
from app.api.slots import LOCAL


def tomorrow(hour=9, minute=0, days=1):
    day = (datetime.now(LOCAL) + timedelta(days=days)).date()
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=LOCAL)


def slot(start, minutes=30):
    return {"starts_at": start.isoformat(), "duration_minutes": minutes}


def publish(world, *slots, login="doctor_a"):
    return world.client.post("/slots", json={"slots": list(slots)}, headers=world.headers(login))


def free(world, login="patient_a", **filters):
    response = world.client.get("/slots/free", params=filters, headers=world.headers(login))
    assert response.status_code == 200
    return response.json()


def test_a_doctor_publishes_ten_slots_at_once(world):
    ten = [slot(tomorrow(9) + timedelta(minutes=30 * n)) for n in range(10)]

    response = publish(world, *ten)

    assert response.status_code == 201 and len(response.json()) == 10
    listed = free(world)
    assert len(listed) == 10 and listed == sorted(listed, key=lambda s: s["starts_at"])
    assert listed[0]["doctor"] == "Doctor a" and listed[0]["clinic"] == "Clinic a"


@pytest.mark.parametrize("start", [tomorrow(9, 0), tomorrow(9, 15), tomorrow(8, 45)])
def test_overlapping_slots_of_one_doctor_are_rejected(world, start):
    publish(world, slot(tomorrow(9, 0)))

    assert publish(world, slot(start)).status_code == 409
    assert len(free(world)) == 1


def test_slots_that_only_touch_and_slots_of_other_doctors_are_fine(world):
    publish(world, slot(tomorrow(9, 0)))

    assert publish(world, slot(tomorrow(9, 30))).status_code == 201
    assert publish(world, slot(tomorrow(9, 0)), login="doctor_b").status_code == 201


def test_a_batch_with_one_overlap_publishes_nothing(world):
    response = publish(world, slot(tomorrow(9)), slot(tomorrow(10)), slot(tomorrow(10, 10)))

    assert response.status_code == 409 and free(world) == []


@pytest.mark.parametrize(
    "bad",
    [
        {"starts_at": "2020-01-01T09:00:00+05:00", "duration_minutes": 30},  # past
        {"starts_at": "2031-01-01T09:00:00", "duration_minutes": 30},  # no time zone
        {"starts_at": "2031-01-01T09:00:00+05:00", "duration_minutes": 0},
        {"starts_at": "2031-01-01T09:00:00+05:00", "duration_minutes": 500},
    ],
)
def test_a_bad_slot_is_rejected(world, bad):
    assert publish(world, bad).status_code == 422


def test_filters_combine_and_booked_or_past_slots_are_not_listed(world):
    publish(world, slot(tomorrow(9)), slot(tomorrow(9, days=2)))
    publish(world, slot(tomorrow(9)), login="doctor_b")
    world.add_slot(hours=-2)
    everything = free(world)
    assert len(everything) == 3
    first = next(s for s in everything if s["doctor"] == "Doctor a")

    day = tomorrow().date().isoformat()
    assert len(free(world, day=day)) == 2
    assert len(free(world, day=day, clinic_id=first["clinic_id"])) == 1
    assert len(free(world, doctor_id=first["doctor_id"], specialty="Therapist")) == 2
    assert free(world, specialty="Cardiologist") == []

    assert world.book("patient_b", first["id"]).status_code == 201
    assert first["id"] not in [s["id"] for s in free(world)]


def test_an_unbooked_slot_can_be_moved_and_removed(world):
    made = publish(world, slot(tomorrow(9)), slot(tomorrow(11))).json()
    headers = world.headers("doctor_a")
    url = f"/slots/{made[0]['id']}"

    moved = world.client.post(url, json=slot(tomorrow(10), 45), headers=headers)
    assert moved.status_code == 200
    onto_other = world.client.post(url, json=slot(tomorrow(11, 10)), headers=headers)
    assert onto_other.status_code == 409

    assert world.client.post(url + "/remove", headers=headers).status_code == 204
    assert [s["id"] for s in free(world)] == [made[1]["id"]]
    assert world.client.post(url + "/remove", headers=headers).status_code == 409
    # the removed time can be published again
    assert publish(world, slot(tomorrow(10), 45)).status_code == 201


def test_a_booked_slot_cannot_be_changed_or_removed_until_the_booking_is_cancelled(world):
    made = publish(world, slot(tomorrow(9))).json()[0]
    appointment = world.book("patient_a", made["id"]).json()
    headers = world.headers("doctor_a")
    url = f"/slots/{made['id']}"

    assert world.client.post(url, json=slot(tomorrow(10)), headers=headers).status_code == 409
    assert world.client.post(url + "/remove", headers=headers).status_code == 409

    world.client.post(f"/appointments/{appointment['id']}/cancel", headers=headers)
    assert world.client.post(url + "/remove", headers=headers).status_code == 204
    with world.session() as session:
        assert session.get(m.Appointment, appointment["id"]).status == "cancelled"


def test_another_doctor_cannot_change_the_slot(world):
    made = publish(world, slot(tomorrow(9))).json()[0]
    other = world.headers("doctor_b")

    assert world.client.post(f"/slots/{made['id']}/remove", headers=other).status_code == 403
    assert world.client.post("/slots/999999/remove", headers=other).status_code == 403


def test_publishing_changing_and_removing_are_journalled(world):
    made = publish(world, slot(tomorrow(9))).json()[0]
    headers = world.headers("doctor_a")
    world.client.post(f"/slots/{made['id']}", json=slot(tomorrow(10)), headers=headers)
    world.client.post(f"/slots/{made['id']}/remove", headers=headers)

    with world.session() as session:
        actions = session.scalars(
            select(m.AuditEvent.action)
            .where(m.AuditEvent.action != "sign_in")
            .order_by(m.AuditEvent.id)
        ).all()
    assert actions == ["publish_slots", "change_slot", "remove_slot"]
