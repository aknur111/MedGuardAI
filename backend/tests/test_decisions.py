import threading

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app import models as m


@pytest.fixture
def alert(world):
    """A critical alert on a prescription that doctor A wrote for patient A."""
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    created = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()
    return {"prescription": created["id"], "id": created["alerts"][0]["id"]}


def decide(world, login, alert_id, action="accept_risk", comment=None):
    body = {"action": action}
    if comment is not None:
        body["comment"] = comment
    return world.client.post(
        f"/alerts/{alert_id}/decision", json=body, headers=world.headers(login)
    )


@pytest.mark.parametrize("comment", [None, "", "   ", "\n\t"])
def test_a_risk_cannot_be_accepted_without_a_comment(world, alert, comment):
    assert decide(world, "doctor_a", alert["id"], comment=comment).status_code == 422

    with world.session() as session:
        assert session.scalars(select(m.Decision)).all() == []


def test_a_risk_accepted_with_a_comment_is_stored_with_the_doctor_and_time(world, alert):
    response = decide(world, "doctor_a", alert["id"], comment="  Benefit outweighs the risk  ")

    assert response.status_code == 201
    body = response.json()
    assert body["action"] == "accept_risk" and body["comment"] == "Benefit outweighs the risk"
    with world.session() as session:
        stored = session.get(m.Decision, body["id"])
        assert stored.alert_id == alert["id"] and stored.created_at is not None
        assert session.get(m.Doctor, stored.doctor_id).full_name == "Doctor a"


@pytest.mark.parametrize("action", ["change", "cancel"])
def test_changing_or_cancelling_needs_no_comment(world, alert, action):
    response = decide(world, "doctor_a", alert["id"], action)

    assert response.status_code == 201 and response.json()["comment"] is None


def test_an_unknown_action_is_rejected(world, alert):
    assert decide(world, "doctor_a", alert["id"], "ignore").status_code == 422


def test_an_alert_gets_one_decision_only(world, alert):
    assert decide(world, "doctor_a", alert["id"], comment="first").status_code == 201

    assert decide(world, "doctor_a", alert["id"], comment="second").status_code == 409


def test_the_decision_shows_on_the_prescription_and_clears_the_open_critical_alert(world, alert):
    url = f"/prescriptions/{alert['prescription']}"
    before = world.client.get(url, headers=world.headers("doctor_a")).json()
    decide(world, "doctor_a", alert["id"], comment="Monitored INR twice a week")
    after = world.client.get(url, headers=world.headers("doctor_a")).json()

    assert before["open_critical"] == 1 and after["open_critical"] == 0
    assert after["alerts"][0]["decision"]["comment"] == "Monitored INR twice a week"
    assert after["alerts"][0]["level"] == "critical"  # the alert itself is never removed


def test_an_accepted_risk_stays_visible_on_the_patient_card(world, alert):
    decide(world, "doctor_a", alert["id"], comment="Benefit outweighs the risk")
    decide_other = world.propose("doctor_a", "a", "naproxen", 250, 2).json()
    decide(world, "doctor_a", decide_other["alerts"][0]["id"], "cancel")

    url = f"/patients/{world.patient_ids['a']}"
    own = world.client.get(url, headers=world.headers("patient_a")).json()
    assert own["accepted_risks"] == []  # the patient never sees the doctor's alerts
    for login in ("doctor_a",):
        card = world.client.get(url, headers=world.headers(login))
        risks = card.json()["accepted_risks"]
        assert [
            (r["drug"], r["level"], r["conflicting"], r["comment"], r["doctor"]) for r in risks
        ] == [("ibuprofen", "critical", "warfarin", "Benefit outweighs the risk", "Doctor a")]
        assert risks[0]["decided_at"]


def test_the_card_of_another_patient_shows_no_accepted_risks(world, alert):
    decide(world, "doctor_a", alert["id"], comment="Benefit outweighs the risk")

    card = world.client.get(
        f"/patients/{world.patient_ids['b']}", headers=world.headers("doctor_b")
    )

    assert card.json()["accepted_risks"] == []


@pytest.mark.parametrize("login", ["doctor_b", "patient_a", "patient_b", "admin"])
def test_nobody_else_can_decide(world, alert, login):
    assert decide(world, login, alert["id"], comment="x").status_code == 403


def test_a_second_doctor_of_the_same_clinic_cannot_decide_for_the_prescriber(world, alert):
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

    assert decide(world, "doctor_a2", alert["id"], comment="x").status_code == 403


def test_a_missing_alert_looks_like_a_forbidden_one(world):
    assert decide(world, "doctor_a", 999999, comment="x").status_code == 403


def test_a_decision_needs_a_session(world, alert):
    response = world.client.post(f"/alerts/{alert['id']}/decision", json={"action": "cancel"})

    assert response.status_code == 401


def test_accepting_a_risk_is_journalled_and_a_refused_attempt_is_not(world, alert):
    decide(world, "doctor_a", alert["id"], comment=None)
    decide(world, "doctor_a", alert["id"], comment="Benefit outweighs the risk")

    with world.session() as session:
        events = session.scalars(
            select(m.AuditEvent).where(m.AuditEvent.action == "accept_risk")
        ).all()
    assert [(e.role, e.object_type, e.object_id) for e in events] == [
        (m.Role.DOCTOR, "alert", alert["id"])
    ]


def test_the_database_itself_allows_one_decision_per_alert(world, alert):
    decide(world, "doctor_a", alert["id"], comment="first")

    with world.session() as session:
        doctor = session.scalar(select(m.Doctor).limit(1))
        session.add(
            m.Decision(alert_id=alert["id"], doctor_id=doctor.id, action=m.DecisionAction.CANCEL)
        )
        with pytest.raises(IntegrityError, match="uq_decisions_alert_id"):
            session.flush()


def test_parallel_requests_for_one_alert_give_exactly_one_decision(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    headers = world.headers("doctor_a")
    rounds = 6

    for ingredient in ["ibuprofen", "naproxen", "diclofenac"] * (rounds // 3):
        alert_id = world.propose("doctor_a", "a", ingredient, 400, 2).json()["alerts"][0]["id"]
        start = threading.Barrier(2)
        codes = []

        def send(action, alert_id=alert_id, start=start, codes=codes):
            start.wait()
            body = {"action": action, "comment": "Benefit outweighs the risk"}
            response = world.client.post(f"/alerts/{alert_id}/decision", json=body, headers=headers)
            codes.append(response.status_code)

        threads = [threading.Thread(target=send, args=(a,)) for a in ("accept_risk", "change")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert sorted(codes) == [201, 409]

    with world.session() as session:
        decisions = session.scalar(select(func.count()).select_from(m.Decision))
        accepted = session.scalar(
            select(func.count())
            .select_from(m.AuditEvent)
            .where(m.AuditEvent.action.in_(["accept_risk", "change_after_alert"]))
        )
    assert decisions == rounds and accepted == rounds  # a refused request leaves no event


def test_a_decision_that_loses_the_race_gets_409_and_leaves_no_event(world, alert, monkeypatch):
    """The other request commits between the check of this one and its commit."""
    from app import audit
    from app.api import prescriptions

    original = audit.record

    def rival_commits_first(session, user, action, **fields):
        with world.session() as other:
            doctor = other.scalar(select(m.Doctor).limit(1))
            other.add(
                m.Decision(
                    alert_id=alert["id"], doctor_id=doctor.id, action=m.DecisionAction.CANCEL
                )
            )
            other.commit()
        original(session, user, action, **fields)

    monkeypatch.setattr(prescriptions.audit, "record", rival_commits_first)

    response = decide(world, "doctor_a", alert["id"], comment="too late")

    assert response.status_code == 409
    monkeypatch.undo()
    with world.session() as session:
        assert session.scalar(select(func.count()).select_from(m.Decision)) == 1
        assert (
            session.scalars(select(m.AuditEvent).where(m.AuditEvent.action == "accept_risk")).all()
            == []
        )
