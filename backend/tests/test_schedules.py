import pytest
from sqlalchemy import select

from app import models as m

START = "2027-01-11"


def prescribe(world, ingredient, dose=10, times=1, days=7, login="doctor_a", **extra):
    response = world.propose(login, "a", ingredient, dose, times, days, **extra)
    assert response.status_code == 201
    return response.json()


def draft(world, *prescriptions, login="doctor_a", **extra):
    body = {"prescription_ids": [p["id"] for p in prescriptions], "start_date": START, **extra}
    url = f"/patients/{world.patient_ids['a']}/schedules"
    return world.client.post(url, json=body, headers=world.headers(login))


def approve(world, schedule_id, login="doctor_a"):
    return world.client.post(f"/schedules/{schedule_id}/approve", headers=world.headers(login))


def read(world, schedule_id, login):
    return world.client.get(f"/schedules/{schedule_id}", headers=world.headers(login))


def mine(world, login="patient_a"):
    return world.client.get("/schedules/mine", headers=world.headers(login))


def move(world, schedule, times, login="doctor_a"):
    body = {"item_id": schedule["items"][0]["id"], "times": times}
    return world.client.post(
        f"/schedules/{schedule['id']}/times", json=body, headers=world.headers(login)
    )


def accept(world, alert_id, login="doctor_a"):
    body = {"action": "accept_risk", "comment": "Benefit outweighs the risk"}
    return world.client.post(
        f"/alerts/{alert_id}/decision", json=body, headers=world.headers(login)
    )


def test_a_draft_has_the_times_meal_relation_and_course_end(world):
    amoxicillin = prescribe(world, "amoxicillin", 500, 3, 5, intake_condition="after food")

    body = draft(world, amoxicillin).json()

    assert body["status"] == "draft" and body["blocking_alerts"] == []
    [item] = body["items"]
    assert (item["drug"], item["meal"]) == ("amoxicillin", "after_meal")
    assert item["times"] == ["08:30", "13:30", "19:30"]
    assert (item["start_date"], item["end_date"]) == ("2027-01-11", "2027-01-15")


def test_an_unapproved_schedule_is_not_visible_to_the_patient(world):
    schedule = draft(world, prescribe(world, "cetirizine")).json()

    assert read(world, schedule["id"], "doctor_a").status_code == 200
    assert read(world, schedule["id"], "patient_a").status_code == 403


def test_after_approval_the_patient_sees_the_own_schedule_only(world):
    schedule = draft(world, prescribe(world, "cetirizine")).json()

    approved = approve(world, schedule["id"])

    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert approved.json()["approved_at"]
    seen = read(world, schedule["id"], "patient_a")
    assert seen.status_code == 200 and seen.json() == approved.json()
    for login in ("patient_b", "doctor_b", "admin"):
        assert read(world, schedule["id"], login).status_code == 403


def test_a_newer_schedule_replaces_the_earlier_one_for_the_patient(world):
    first = draft(world, prescribe(world, "cetirizine")).json()
    approve(world, first["id"])
    second = draft(world, prescribe(world, "salbutamol", 4, 3)).json()
    approve(world, second["id"])

    assert read(world, first["id"], "patient_a").status_code == 403
    assert read(world, first["id"], "doctor_a").json()["status"] == "superseded"
    assert read(world, second["id"], "patient_a").status_code == 200


def test_the_patient_lists_the_own_approved_schedules_only(world):
    schedule = draft(world, prescribe(world, "cetirizine")).json()
    assert mine(world).status_code == 200 and mine(world).json() == []

    approved = approve(world, schedule["id"]).json()

    assert mine(world).json() == [approved]
    assert mine(world, "patient_b").json() == []
    for login in ("doctor_a", "admin"):
        assert mine(world, login).status_code == 403
    assert world.client.get("/schedules/mine").status_code == 401


def test_the_list_leaves_out_a_replaced_schedule_and_keeps_another_doctors(world):
    first = draft(world, prescribe(world, "cetirizine")).json()
    approve(world, first["id"])
    colleague = world.add_colleague()
    other = draft(world, prescribe(world, "salbutamol", 4, 3, login=colleague), login=colleague)
    approve(world, other.json()["id"], login=colleague)
    newer = draft(world, prescribe(world, "omeprazole", 20), start_date="2027-01-04").json()
    approve(world, newer["id"])

    # in order of the start date; the first schedule was replaced by the newer one
    assert [s["id"] for s in mine(world).json()] == [newer["id"], other.json()["id"]]


def test_an_intake_condition_that_is_not_understood_must_be_chosen(world):
    prescription = prescribe(world, "cetirizine", intake_condition="with grapefruit juice")

    assert draft(world, prescription).status_code == 422
    chosen = draft(world, prescription, relations={str(prescription["id"]): "bedtime"})
    assert chosen.status_code == 201 and chosen.json()["items"][0]["times"] == ["22:00"]


def test_a_regimen_that_cannot_keep_the_constraints_is_refused_and_not_stored(world):
    prescription = prescribe(world, "naproxen", 250, 3, intake_condition="after food")

    response = draft(world, prescription)

    assert response.status_code == 422 and "naproxen" in response.json()["detail"]
    with world.session() as session:
        assert session.scalars(select(m.Schedule)).all() == []


def test_the_doctor_moves_the_times_within_the_constraints(world):
    schedule = draft(world, prescribe(world, "amoxicillin", 500, 2)).json()

    moved = move(world, schedule, ["21:00", "09:00"])

    assert moved.status_code == 200 and moved.json()["items"][0]["times"] == ["09:00", "21:00"]


@pytest.mark.parametrize("times", [["09:00"], ["09:00", "10:00"], ["09:00", "25:00"]])
def test_times_that_break_a_constraint_are_refused(world, times):
    schedule = draft(world, prescribe(world, "amoxicillin", 500, 2)).json()

    assert move(world, schedule, times).status_code == 422
    assert read(world, schedule["id"], "doctor_a").json()["items"] == schedule["items"]


def test_an_approved_schedule_can_no_longer_be_changed(world):
    schedule = draft(world, prescribe(world, "amoxicillin", 500, 2)).json()
    approve(world, schedule["id"])

    assert move(world, schedule, ["09:00", "21:00"]).status_code == 409
    assert approve(world, schedule["id"]).status_code == 409


def test_an_open_critical_alert_blocks_approval_until_the_risk_is_accepted(world):
    world.add_entry("a", "allergy", "Пенициллины", "amoxicillin")
    prescription = prescribe(world, "amoxicillin", 500, 3)
    schedule = draft(world, prescription).json()

    refused = approve(world, schedule["id"])

    assert refused.status_code == 409
    [alert_id] = refused.json()["detail"]["alert_ids"]
    assert alert_id == prescription["alerts"][0]["id"]
    accept(world, alert_id)
    assert approve(world, schedule["id"]).status_code == 200


def test_the_final_regimen_finds_a_conflict_between_two_new_medicines(world):
    warfarin = prescribe(world, "warfarin", 5, 1)
    ibuprofen = prescribe(world, "ibuprofen", 400, 3)
    assert warfarin["alerts"] == ibuprofen["alerts"] == []  # neither saw the other

    schedule = draft(world, warfarin, ibuprofen).json()

    [blocking] = schedule["blocking_alerts"]  # one conflict, not one from each side
    assert {blocking["drug"], blocking["conflicting"]} == {"warfarin", "ibuprofen"}
    assert approve(world, schedule["id"]).status_code == 409
    assert accept(world, blocking["id"]).status_code == 201
    assert approve(world, schedule["id"]).status_code == 200


def test_the_check_before_approval_sees_a_change_of_the_chart(world):
    schedule = draft(world, prescribe(world, "amoxicillin", 500, 3)).json()
    assert schedule["blocking_alerts"] == []
    world.add_entry("a", "allergy", "Пенициллины", "amoxicillin")

    refused = approve(world, schedule["id"])

    assert refused.status_code == 409
    now = read(world, schedule["id"], "doctor_a").json()
    assert now["status"] == "draft"
    assert [a["id"] for a in now["blocking_alerts"]] == refused.json()["detail"]["alert_ids"]
    # Asking again does not record the same finding twice.
    assert approve(world, schedule["id"]).json() == refused.json()


def test_another_doctors_approved_medicines_are_part_of_the_final_regimen(world):
    colleague = world.add_colleague()
    warfarin = prescribe(world, "warfarin", 5, 1, 30, login=colleague)
    theirs = draft(world, warfarin, login=colleague).json()
    assert approve(world, theirs["id"], login=colleague).status_code == 200

    mine = draft(world, prescribe(world, "ibuprofen", 400, 3)).json()

    assert [b["conflicting"] for b in mine["blocking_alerts"]] == ["warfarin"]
    # The colleague's schedule stays visible to the patient.
    assert read(world, theirs["id"], "patient_a").status_code == 200


def test_a_cancelled_prescription_cannot_be_scheduled_or_approved(world):
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    prescription = prescribe(world, "ibuprofen", 400, 3)
    early = draft(world, prescription).json()
    body = {"action": "cancel"}
    world.client.post(
        f"/alerts/{prescription['alerts'][0]['id']}/decision",
        json=body,
        headers=world.headers("doctor_a"),
    )

    assert draft(world, prescription).status_code == 409
    assert approve(world, early["id"]).status_code == 409


def test_only_own_prescriptions_of_this_patient_can_be_scheduled(world):
    colleague = world.add_colleague()
    theirs = prescribe(world, "cetirizine", login=colleague)
    mine = prescribe(world, "salbutamol", 4, 3)

    assert draft(world, theirs).status_code == 422
    assert draft(world, mine, {"id": 999999}).status_code == 422
    assert draft(world, mine, mine).status_code == 422
    assert draft(world).status_code == 422


@pytest.mark.parametrize("login", ["doctor_b", "patient_a", "admin"])
def test_others_cannot_create_edit_or_approve(world, login):
    prescription = prescribe(world, "cetirizine")
    schedule = draft(world, prescription).json()

    assert draft(world, prescription, login=login).status_code == 403
    assert move(world, schedule, ["09:00"], login=login).status_code == 403
    assert approve(world, schedule["id"], login=login).status_code == 403


def test_a_colleague_cannot_approve_another_doctors_draft(world):
    schedule = draft(world, prescribe(world, "cetirizine")).json()

    assert approve(world, schedule["id"], login=world.add_colleague()).status_code == 403


def test_creating_editing_and_approving_are_journalled(world):
    schedule = draft(world, prescribe(world, "cetirizine")).json()
    move(world, schedule, ["09:00"])
    approve(world, schedule["id"])

    with world.session() as session:
        events = session.scalars(
            select(m.AuditEvent)
            .where(m.AuditEvent.object_type == "schedule")
            .order_by(m.AuditEvent.id)
        ).all()
    assert [(e.action, e.object_id) for e in events] == [
        ("create_schedule", schedule["id"]),
        ("edit_schedule", schedule["id"]),
        ("approve_schedule", schedule["id"]),
    ]


def colleague_schedule(world, start, days=5):
    """An approved schedule of warfarin by another doctor of the clinic."""
    colleague = world.add_colleague()
    warfarin = prescribe(world, "warfarin", 5, 1, days, login=colleague)
    made = draft(world, warfarin, login=colleague, start_date=start).json()
    assert approve(world, made["id"], login=colleague).status_code == 200


@pytest.mark.parametrize(
    ("other_starts", "mine_starts", "conflict"),
    [
        ("2027-03-01", "2027-01-11", False),  # the other one begins after mine has ended
        ("2027-01-01", "2027-02-01", False),  # the other one ended before mine begins
        ("2027-01-14", "2027-01-11", False),  # begins the day after mine ends (11th to 13th)
        ("2027-01-13", "2027-01-11", True),  # begins on the last day of mine
        ("2027-01-09", "2027-01-11", True),  # still running when mine begins
        ("2027-01-11", "2027-01-11", True),
        ("2027-01-10", "2027-01-11", True),  # 5 days from the 10th: runs on the 11th
    ],
)
def test_only_medicines_taken_at_the_same_time_are_checked(
    world, other_starts, mine_starts, conflict
):
    colleague_schedule(world, other_starts)

    mine = draft(world, prescribe(world, "ibuprofen", 400, 3, 3), start_date=mine_starts).json()

    assert bool(mine["blocking_alerts"]) is conflict
    if not conflict:
        assert approve(world, mine["id"]).status_code == 200
