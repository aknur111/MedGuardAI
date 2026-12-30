"""A patient never sees the doctor's alerts or decisions (role table of the requirements)."""

import json

COMMENT = "Тайный комментарий врача"


def alert_data(value):
    """Everything in a reply that belongs to a safety check."""
    keys = {"alerts", "rule_code", "mechanism", "open_critical", "dose_status", "gaps", "decision"}
    lists = {"accepted_risks", "blocking_alerts"}
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key in keys or (key in lists and item):
                found.append(key)
            found += alert_data(item)
    elif isinstance(value, list):
        for item in value:
            found += alert_data(item)
    return found


def test_no_reply_to_a_patient_carries_an_alert_or_a_decision(world):
    client = world.client
    doctor = world.headers("doctor_a")
    base = f"/patients/{world.patient_ids['a']}"
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    risky = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()
    alert = risky["alerts"][0]
    client.post(
        f"/alerts/{alert['id']}/decision",
        json={"action": "accept_risk", "comment": COMMENT},
        headers=doctor,
    )
    plain = world.propose("doctor_a", "a", "cetirizine", 10, 1).json()
    body = {"prescription_ids": [plain["id"]], "start_date": "2027-01-11"}
    schedule = client.post(base + "/schedules", json=body, headers=doctor).json()
    client.post(f"/schedules/{schedule['id']}/approve", headers=doctor)
    # the chart changes later, and a new draft adds an alert to the approved prescription
    world.add_entry("a", "allergy", "Антигистаминные", "cetirizine")
    client.post(base + "/schedules", json=body, headers=doctor)
    seen_by_doctor = client.get(f"/schedules/{schedule['id']}", headers=doctor).json()
    assert seen_by_doctor["blocking_alerts"], "the scenario needs an alert on the schedule"
    world.book("patient_a", world.add_slot())

    patient = world.headers("patient_a")
    ids = {
        "patient_id": world.patient_ids["a"],
        "prescription_id": risky["id"],
        "schedule_id": schedule["id"],
        "visit_id": 1,
    }
    reached = []
    for path, methods in client.app.openapi()["paths"].items():
        if "get" not in methods:
            continue
        query = {"/icd10": "?query=I10", "/appointments": "?day=2027-01-11"}.get(path, "")
        response = client.get(path.format(**ids) + query, headers=patient)
        if response.status_code != 200:
            assert response.status_code == 403, (path, response.status_code)
            continue
        reached.append(path)
        assert COMMENT not in response.text, path
        assert alert["mechanism"] not in response.text, path
        assert alert_data(json.loads(response.text)) == [], path

    # the scan really went through the patient's own pages
    pages = {"/patients/{patient_id}", "/schedules/{schedule_id}", "/schedules/mine"}
    assert pages <= set(reached)
    assert "/prescriptions/{prescription_id}" not in reached
    profile = {"full_name": "Patient A", "birth_date": "2000-01-01", "sex": "f"}
    changed = client.post(
        base + "/profile", json=profile | {"phone": "+77010000001"}, headers=patient
    )
    assert changed.status_code == 200 and COMMENT not in changed.text
    assert alert_data(changed.json()) == []
