"""FR-45: a scripted session of 20 actions leaves exactly 20 events with the right user."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import models as m


def test_a_scripted_session_of_20_actions_leaves_20_correct_events(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    client, a, b = world.client, world.patient_ids["a"], world.patient_ids["b"]
    expected = []  # (login, action, object_type, object_id, success)
    started = datetime.now(UTC)

    def sign_in(login, password=None):
        response = world.sign_in(login, password)
        ok = response.status_code == 200
        expected.append((login, "sign_in", None, None, ok))
        return world.bearer(response.json()["access_token"]) if ok else None

    def sign_out(login, headers):
        assert client.post("/auth/logout", headers=headers).status_code == 204
        expected.append((login, "sign_out", None, None, True))

    def open_record(login, headers, patient_id):
        assert client.get(f"/patients/{patient_id}", headers=headers).status_code == 200
        expected.append((login, "open_record", "patient", patient_id, True))

    def propose(login, headers, patient_id, ingredient):
        body = {
            "drug_id": world.drug_ids[ingredient],
            "dose_mg": 400,
            "times_per_day": 2,
            "duration_days": 5,
        }
        response = client.post(f"/patients/{patient_id}/prescriptions", json=body, headers=headers)
        assert response.status_code == 201
        expected.append((login, "safety_check", "prescription", response.json()["id"], True))
        return response.json()

    def decide(login, headers, alert_id, action, comment=None, journal=None):
        body = {"action": action, "comment": comment}
        assert (
            client.post(f"/alerts/{alert_id}/decision", json=body, headers=headers).status_code
            == 201
        )
        expected.append((login, journal, "alert", alert_id, True))

    doctor = sign_in("doctor_a")  # 1
    assert sign_in("doctor_a", "wrong password") is None  # 2
    open_record("doctor_a", doctor, a)  # 3
    open_record("doctor_a", doctor, a)  # 4
    propose("doctor_a", doctor, a, "paracetamol")  # 5
    ibuprofen = propose("doctor_a", doctor, a, "ibuprofen")  # 6
    naproxen = propose("doctor_a", doctor, a, "naproxen")  # 7
    diclofenac = propose("doctor_a", doctor, a, "diclofenac")  # 8
    decide(
        "doctor_a", doctor, ibuprofen["alerts"][0]["id"], "accept_risk", "Monitored", "accept_risk"
    )  # 9
    decide(
        "doctor_a", doctor, naproxen["alerts"][0]["id"], "change", None, "change_after_alert"
    )  # 10
    decide(
        "doctor_a", doctor, diclofenac["alerts"][0]["id"], "cancel", None, "cancel_after_alert"
    )  # 11
    patient = sign_in("patient_a")  # 12
    sign_out("patient_a", patient)  # 13
    other = sign_in("doctor_b")  # 14
    open_record("doctor_b", other, b)  # 15
    propose("doctor_b", other, b, "paracetamol")  # 16
    propose("doctor_b", other, b, "ibuprofen")  # 17
    sign_out("doctor_b", other)  # 18
    admin = sign_in("admin")  # 19
    sign_out("admin", admin)  # 20
    assert len(expected) == 20

    # Reading, refused and invalid requests are not events of this list.
    assert client.get(f"/prescriptions/{ibuprofen['id']}", headers=doctor).status_code == 200
    assert client.get(f"/patients/{b}", headers=doctor).status_code == 403
    refused = {"action": "accept_risk"}
    alert_id = ibuprofen["alerts"][0]["id"]
    assert (
        client.post(f"/alerts/{alert_id}/decision", json=refused, headers=doctor).status_code == 422
    )

    with world.session() as session:
        logins = {u.id: u.login for u in session.scalars(select(m.User))}
        events = session.scalars(select(m.AuditEvent).order_by(m.AuditEvent.id)).all()

    assert [
        (logins.get(e.user_id), e.action, e.object_type, e.object_id, e.success) for e in events
    ] == expected
    finished = datetime.now(UTC)
    # the database stamps the time, and its clock may differ slightly from this one
    slack = timedelta(seconds=5)
    assert all(started - slack <= e.occurred_at <= finished + slack for e in events)
    assert [e.occurred_at for e in events] == sorted(e.occurred_at for e in events)
    roles = {e.action: e.role for e in events if logins.get(e.user_id) == "admin"}
    assert roles == {"sign_in": m.Role.ADMINISTRATOR, "sign_out": m.Role.ADMINISTRATOR}


def test_the_application_has_no_endpoint_that_edits_or_deletes_events(world):
    paths = world.client.app.openapi()["paths"]

    journal = {p: m for p, m in paths.items() if any(w in p for w in ("audit", "event", "journal"))}
    assert journal and all(set(methods) == {"get"} for methods in journal.values())
    for methods in paths.values():
        assert not {"put", "patch", "delete"} & set(methods)
