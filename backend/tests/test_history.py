import pytest
from sqlalchemy import select

from app import models as m


def history_url(world, letter="a"):
    return f"/patients/{world.patient_ids[letter]}/history"


def add(world, login="patient_a", **entry):
    body = {"kind": "note", "title": "Плохо сплю"} | entry
    return world.client.post(history_url(world), json=body, headers=world.headers(login))


def read(world, login="doctor_a"):
    return world.client.get(history_url(world), headers=world.headers(login)).json()


def review(world, entry_id, verdict, login="doctor_a", entry=None):
    body = {"verdict": verdict} | ({"entry": entry} if entry else {})
    return world.client.post(f"/history/{entry_id}/review", json=body, headers=world.headers(login))


def test_one_entry_of_each_type_reaches_the_doctor_with_label_and_date(world):
    sent = [
        {"kind": "past_illness", "title": "Аппендэктомия"},
        {"kind": "condition", "title": "Гастрит", "code": "K29.5"},
        {"kind": "allergy", "title": "Пенициллины", "details": "крапивница"},
        {"kind": "medication", "title": "Омега-3", "details": "1 раз в день"},
        {"kind": "note", "title": "Часто болит голова"},
    ]
    for entry in sent:
        assert add(world, **entry).status_code == 201

    seen = read(world)

    assert [e["kind"] for e in seen] == [e["kind"] for e in sent]
    assert {e["source"] for e in seen} == {"patient_reported"}
    assert all(e["recorded_at"] and e["status"] == "active" for e in seen)
    assert seen[1]["code_name"] == "Хронический гастрит"
    assert seen[2]["details"] == "крапивница" and seen[2]["mapped"] is False


def test_the_patient_edits_an_entry_and_the_old_text_stays_in_the_log(world):
    first = add(world, kind="medication", title="Омега-3", details="1 раз в день").json()

    response = world.client.post(
        f"/history/{first['id']}",
        json={"kind": "medication", "title": "Омега-3", "details": "2 раза в день"},
        headers=world.headers("patient_a"),
    )

    assert response.status_code == 201 and response.json()["replaces_id"] == first["id"]
    assert [(e["details"], e["status"]) for e in read(world, "patient_a")] == [
        ("1 раз в день", "withdrawn"),
        ("2 раза в день", "active"),
    ]


def test_a_withdrawn_medicine_leaves_the_safety_check(world):
    warfarin = add(
        world, kind="medication", title="Варфарин", drug_id=world.drug_ids["warfarin"]
    ).json()
    assert world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()["alerts"]

    response = world.client.post(
        f"/history/{warfarin['id']}/withdraw", headers=world.headers("patient_a")
    )

    assert response.status_code == 200 and response.json()["status"] == "withdrawn"
    assert world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()["alerts"] == []


def test_a_patient_reported_allergy_is_used_by_the_check_before_review(world):
    add(world, kind="allergy", title="Пенициллины", drug_id=world.drug_ids["amoxicillin"])

    alerts = world.propose("doctor_a", "a", "amoxicillin").json()["alerts"]

    assert [a["level"] for a in alerts] == ["critical"]


def test_confirming_changes_the_label(world):
    entry = add(world).json()

    response = review(world, entry["id"], "confirm")

    assert response.status_code == 200 and response.json()["source"] == "doctor_confirmed"
    assert [e["source"] for e in read(world, "patient_a")] == ["doctor_confirmed"]


def test_a_rejected_entry_stays_in_the_log_and_triggers_no_alert(world):
    entry = add(
        world, kind="allergy", title="Пенициллины", drug_id=world.drug_ids["amoxicillin"]
    ).json()

    assert review(world, entry["id"], "reject").json()["status"] == "rejected"

    assert world.propose("doctor_a", "a", "amoxicillin").json()["alerts"] == []
    assert [(e["title"], e["status"]) for e in read(world)] == [("Пенициллины", "rejected")]


def test_a_correction_replaces_the_entry_with_the_doctors_values(world):
    entry = add(world, kind="medication", title="варфорин").json()
    corrected = {
        "kind": "medication",
        "title": "Варфарин",
        "drug_id": world.drug_ids["warfarin"],
    }

    response = review(world, entry["id"], "correct", entry=corrected)

    assert response.status_code == 200
    assert response.json()["replaces_id"] == entry["id"]
    assert response.json()["source"] == "doctor_confirmed" and response.json()["mapped"]
    assert [e["status"] for e in read(world)] == ["withdrawn", "active"]
    body = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()
    assert [a["conflicting"] for a in body["alerts"]] == ["warfarin"]


@pytest.mark.parametrize("verdict", ["confirm", "reject"])
def test_a_reviewed_entry_cannot_be_reviewed_or_changed_again(world, verdict):
    entry = add(world).json()
    review(world, entry["id"], verdict)
    patient = world.headers("patient_a")

    assert review(world, entry["id"], "confirm").status_code == 409
    again = {"kind": "note", "title": "x"}
    assert (
        world.client.post(f"/history/{entry['id']}", json=again, headers=patient).status_code == 409
    )
    withdraw = world.client.post(f"/history/{entry['id']}/withdraw", headers=patient)
    assert withdraw.status_code == 409


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "diagnosis"},
        {"title": "  "},
        {"kind": "condition", "code": "29"},
        {"kind": "allergy", "code": "K29.5"},
        {"kind": "note", "drug_id": 1},
        {"kind": "medication", "drug_id": 999999},
    ],
)
def test_a_bad_entry_is_rejected(world, bad):
    assert add(world, **bad).status_code == 422
    assert read(world) == []


@pytest.mark.parametrize(
    "body",
    [{"verdict": "correct"}, {"verdict": "confirm", "entry": {"kind": "note", "title": "x"}}],
)
def test_a_review_with_the_wrong_values_is_rejected(world, body):
    entry = add(world).json()

    response = world.client.post(
        f"/history/{entry['id']}/review", json=body, headers=world.headers("doctor_a")
    )

    assert response.status_code == 422


def test_a_patient_cannot_see_or_change_another_patients_history(world):
    entry = add(world).json()
    other = world.headers("patient_b")
    url = f"/history/{entry['id']}"

    assert world.client.get(history_url(world), headers=other).status_code == 403
    assert add(world, login="patient_b").status_code == 403
    assert (
        world.client.post(url, json={"kind": "note", "title": "x"}, headers=other).status_code
        == 403
    )
    assert world.client.post(url + "/withdraw", headers=other).status_code == 403
    assert world.client.post("/history/999999/withdraw", headers=other).status_code == 403


def test_a_doctor_of_another_clinic_cannot_review(world):
    entry = add(world).json()

    assert review(world, entry["id"], "confirm", login="doctor_b").status_code == 403


def test_changes_and_openings_are_journalled(world):
    entry = add(world).json()
    read(world)
    review(world, entry["id"], "confirm")

    with world.session() as session:
        events = session.scalars(
            select(m.AuditEvent).where(m.AuditEvent.action != "sign_in").order_by(m.AuditEvent.id)
        ).all()
    assert [(e.role, e.action, e.object_id) for e in events] == [
        ("patient", "add_entry", entry["id"]),
        ("doctor", "open_record", world.patient_ids["a"]),
        ("doctor", "confirm_entry", entry["id"]),
    ]


def stop(world, entry_id, login="doctor_a"):
    return world.client.post(f"/history/{entry_id}/stop", headers=world.headers(login))


@pytest.mark.parametrize("source", ["doctor_confirmed", "visit_record", "patient_reported"])
def test_a_doctor_stops_a_medicine_of_any_source_and_the_alerts_end(world, source):
    entry_id = world.add_entry("a", "medication", "Варфарин", "warfarin", source=source)
    assert world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()["alerts"]

    response = stop(world, entry_id)

    assert response.status_code == 200 and response.json()["status"] == "withdrawn"
    assert world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()["alerts"] == []
    assert [(e["title"], e["status"]) for e in read(world)] == [("Варфарин", "withdrawn")]
    assert stop(world, entry_id).status_code == 409


@pytest.mark.parametrize("kind", ["allergy", "condition", "past_illness", "note"])
def test_only_a_medicine_can_be_stopped(world, kind):
    entry_id = world.add_entry("a", kind, "x")

    assert stop(world, entry_id).status_code == 409
    assert [e["status"] for e in read(world)] == ["active"]


@pytest.mark.parametrize("login", ["patient_a", "doctor_b", "admin"])
def test_only_a_doctor_of_the_clinic_stops_a_medicine(world, login):
    entry_id = world.add_entry("a", "medication", "Варфарин", "warfarin")

    assert stop(world, entry_id, login=login).status_code == 403


def test_stopping_a_medicine_is_journalled(world):
    entry_id = world.add_entry("a", "medication", "Варфарин", "warfarin")
    stop(world, entry_id)

    with world.session() as session:
        events = session.scalars(
            select(m.AuditEvent).where(m.AuditEvent.action == "stop_medicine")
        ).all()
    assert [(e.role, e.object_type, e.object_id) for e in events] == [
        ("doctor", "history_entry", entry_id)
    ]
