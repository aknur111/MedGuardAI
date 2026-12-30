from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select

from app import models as m


def alerts_of(response):
    return response.json()["alerts"]


def test_a_doctor_proposal_is_stored_and_checked_at_once(world):
    response = world.propose(
        "doctor_a", "a", "paracetamol", 500, 3, 5, intake_condition="after food"
    )

    assert response.status_code == 201
    body = response.json()
    assert body["drug"] == "paracetamol" and body["dose_mg"] == 500
    assert (body["times_per_day"], body["duration_days"]) == (3, 5)
    assert body["intake_condition"] == "after food"
    assert body["summary"] == "no_findings" and body["dose_status"] == "within_range"
    assert body["alerts"] == [] and body["gaps"] == [] and body["open_critical"] == 0
    with world.session() as session:
        stored = session.get(m.Prescription, body["id"])
        assert stored.patient_id == world.patient_ids["a"] and stored.check_summary == "no_findings"


def test_an_alert_carries_the_six_elements_of_fr_28(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")

    body = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()

    assert body["summary"] == "alerts" and body["open_critical"] == 1
    alert = alerts_of(world.propose("doctor_a", "a", "ibuprofen", 400, 3))[0]
    assert alert["level"] == "critical" and alert["collapsed_by_default"] is False
    assert alert["proposed"] == "ibuprofen" and alert["conflicting"] == "warfarin"
    assert alert["mechanism"] and alert["recommendation"] and alert["patient_factor"]
    assert alert["source"]["name"] and alert["source"]["version"] and alert["source"]["date"]
    assert alert["rule_code"].startswith("IX-") and alert["decision"] is None


def test_the_penicillin_allergy_and_amoxicillin_case_is_critical(world):
    world.add_entry("a", "allergy", "Пенициллины", "amoxicillin")

    body = world.propose("doctor_a", "a", "amoxicillin").json()

    assert [a["level"] for a in body["alerts"]] == ["critical"]
    assert body["alerts"][0]["rule_code"] == "ALG-SUBSTANCE"


def test_informational_alerts_start_collapsed_and_come_last(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    world.add_entry("a", "medication", "Омез", "omeprazole")

    body = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()

    levels = [a["level"] for a in body["alerts"]]
    assert levels[0] == "critical"
    assert all(a["collapsed_by_default"] == (a["level"] == "informational") for a in body["alerts"])


def test_the_dose_is_judged_against_the_label_range(world):
    body = world.propose("doctor_a", "a", "paracetamol", 1500, 4).json()

    assert body["dose_status"] == "exceeded"
    assert body["alerts"][0]["rule_code"] == "DOSE-RANGE"


def test_rejected_entries_are_not_used_by_the_check(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin", status="rejected")

    assert world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()["alerts"] == []


def test_a_chart_entry_that_is_not_mapped_gives_insufficient_data_not_no_risk(world):
    world.add_entry("a", "medication", "травяной сбор")

    body = world.propose("doctor_a", "a", "paracetamol", 500, 3).json()

    assert body["summary"] == "insufficient_data" and body["alerts"] == []
    assert any("травяной сбор" in gap for gap in body["gaps"])


def test_an_empty_knowledge_base_gives_insufficient_data(world):
    with world.session() as session:
        session.execute(delete(m.Rule))
        session.commit()

    body = world.propose("doctor_a", "a", "paracetamol", 500, 3).json()

    assert body["summary"] == "insufficient_data"


def test_the_stored_result_can_be_read_again_unchanged(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    created = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()

    again = world.client.get(f"/prescriptions/{created['id']}", headers=world.headers("doctor_a"))

    assert again.status_code == 200 and again.json() == created


def test_only_doctors_of_the_clinic_read_a_prescription_and_its_alerts(world):
    created = world.propose("doctor_a", "a", "paracetamol", 500, 3).json()
    url = f"/prescriptions/{created['id']}"

    assert world.client.get(url, headers=world.headers("doctor_a")).status_code == 200
    for login in ("patient_a", "patient_b", "doctor_b", "admin"):
        assert world.client.get(url, headers=world.headers(login)).status_code == 403
    assert (
        world.client.get("/prescriptions/999999", headers=world.headers("doctor_a")).status_code
        == 403
    )


@pytest.mark.parametrize("login", ["patient_a", "admin", "doctor_b"])
def test_only_a_doctor_of_the_clinic_can_propose(world, login):
    assert world.propose(login, "a", "paracetamol").status_code == 403


def test_a_proposal_needs_a_session(world):
    url = f"/patients/{world.patient_ids['a']}/prescriptions"

    assert world.client.post(url, json={}).status_code == 401


@pytest.mark.parametrize(
    "bad",
    [
        {"dose_mg": 0},
        {"dose_mg": -5},
        {"times_per_day": 0},
        {"times_per_day": 25},
        {"duration_days": 0},
    ],
)
def test_a_dose_that_is_not_sensible_is_rejected(world, bad):
    assert world.propose("doctor_a", "a", "paracetamol", **bad).status_code == 422


def test_an_unknown_medicine_is_rejected(world):
    url = f"/patients/{world.patient_ids['a']}/prescriptions"
    body = {"drug_id": 999999, "dose_mg": 5, "times_per_day": 1, "duration_days": 1}

    response = world.client.post(url, json=body, headers=world.headers("doctor_a"))

    assert response.status_code == 422


def test_a_visit_of_another_patient_is_rejected(world):
    with world.session() as session:
        doctor = session.scalar(select(m.Doctor).join(m.User).where(m.User.login == "doctor_a"))
        visit = m.Visit(patient_id=world.patient_ids["b"], doctor_id=doctor.id, note="x")
        own = m.Visit(patient_id=world.patient_ids["a"], doctor_id=doctor.id, note="y")
        session.add_all([visit, own])
        session.commit()
        other_id, own_id = visit.id, own.id

    assert world.propose("doctor_a", "a", "paracetamol", visit_id=other_id).status_code == 422
    stored = world.propose("doctor_a", "a", "paracetamol", visit_id=own_id)
    assert stored.status_code == 201
    with world.session() as session:
        assert session.get(m.Prescription, stored.json()["id"]).visit_id == own_id


def test_the_safety_check_is_journalled_with_the_doctor_and_the_prescription(world):
    created = world.propose("doctor_a", "a", "paracetamol").json()

    with world.session() as session:
        events = session.scalars(
            select(m.AuditEvent).where(m.AuditEvent.action == "safety_check")
        ).all()
    assert [(e.role, e.object_type, e.object_id, e.success) for e in events] == [
        (m.Role.DOCTOR, "prescription", created["id"], True)
    ]
    assert datetime.now(UTC) - events[0].occurred_at < timedelta(minutes=1)
