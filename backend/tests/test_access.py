"""Permission matrix: every endpoint is called by every role and without a session."""

from datetime import UTC, datetime, timedelta
from itertools import count
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models import AuditEvent, Doctor, User

CALLERS = [None, "admin", "doctor_a", "doctor_b", "patient_a", "patient_b"]
EVERYONE = set(CALLERS)
SIGNED_IN = EVERYONE - {None}

# (method, path in the API schema): callers that may use it.
MATRIX = {
    ("get", "/health"): EVERYONE,
    ("post", "/auth/login"): EVERYONE,
    ("post", "/auth/register"): EVERYONE,
    ("post", "/auth/logout"): SIGNED_IN,
    ("get", "/auth/me"): SIGNED_IN,
    ("get", "/patients"): {"doctor_a", "doctor_b"},
    # The record of patient A, who belongs to clinic A.
    ("get", "/patients/{patient_id}"): {"doctor_a", "patient_a"},
    ("post", "/patients/{patient_id}/prescriptions"): {"doctor_a"},
    ("get", "/prescriptions/{prescription_id}"): {"doctor_a"},
    ("post", "/alerts/{alert_id}/decision"): {"doctor_a"},
    ("post", "/alerts/{alert_id}/explanation"): {"doctor_a"},
    ("post", "/patients/{patient_id}/visits"): {"doctor_a"},
    ("get", "/patients/{patient_id}/visits"): {"doctor_a"},
    ("get", "/visits/{visit_id}"): {"doctor_a"},
    ("post", "/visits/{visit_id}/versions"): {"doctor_a"},
    ("post", "/visits/{visit_id}/entities"): {"doctor_a"},
    ("post", "/visits/{visit_id}/extract"): {"doctor_a"},
    ("post", "/patients/{patient_id}/schedules"): {"doctor_a"},
    ("get", "/schedules/mine"): {"patient_a", "patient_b"},
    # The approved schedule of patient A.
    ("get", "/schedules/{schedule_id}"): {"doctor_a", "patient_a"},
    ("get", "/schedules/{schedule_id}/pdf"): {"doctor_a"},
    ("post", "/schedules/{schedule_id}/times"): {"doctor_a"},
    ("post", "/schedules/{schedule_id}/approve"): {"doctor_a"},
    ("post", "/patients/{patient_id}/profile"): {"patient_a"},
    ("get", "/icd10"): {"doctor_a", "doctor_b", "patient_a", "patient_b"},
    ("get", "/drugs"): {"doctor_a", "doctor_b"},
    ("get", "/patients/{patient_id}/history"): {"doctor_a", "patient_a"},
    ("post", "/patients/{patient_id}/history"): {"patient_a"},
    ("post", "/history/{entry_id}"): {"patient_a"},
    ("post", "/history/{entry_id}/withdraw"): {"patient_a"},
    ("post", "/history/{entry_id}/review"): {"doctor_a"},
    # An active medicine of patient A.
    ("post", "/history/{entry_id}/stop"): {"doctor_a"},
    ("post", "/slots"): {"doctor_a", "doctor_b"},
    ("get", "/slots/free"): {"doctor_a", "doctor_b", "patient_a", "patient_b"},
    ("post", "/slots/{slot_id}"): {"doctor_a"},
    ("post", "/slots/{slot_id}/remove"): {"doctor_a"},
    ("post", "/slots/{slot_id}/book"): {"patient_a", "patient_b"},
    ("get", "/appointments"): {"doctor_a", "doctor_b"},
    ("get", "/appointments/mine"): {"patient_a", "patient_b"},
    ("post", "/appointments/{appointment_id}/cancel"): {"doctor_a", "patient_a"},
    ("post", "/appointments/{appointment_id}/questionnaire"): {"patient_a"},
    ("get", "/admin/statistics"): {"admin"},
    ("get", "/admin/clinics"): {"admin"},
    ("post", "/admin/doctors/{doctor_id}/activation"): {"admin"},
    ("get", "/admin/journal/logins"): {"admin"},
    ("get", "/admin/journal/events"): {"admin"},
    ("get", "/admin/journal/logins.csv"): {"admin"},
    ("get", "/admin/journal/events.csv"): {"admin"},
}


# a different hour for every slot, so that no two slots or bookings overlap
HOURS = count(24, 3)


def fixture_ids(world):
    """A prescription of patient A with one critical alert, made by doctor A."""
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    created = world.propose("doctor_a", "a", "ibuprofen", 400, 3).json()
    visit = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        json={"note": "Complaints of headache"},
        headers=world.headers("doctor_a"),
    ).json()
    doctor = world.headers("doctor_a")
    entry_id = world.add_entry("a", "note", "Snores", source="patient_reported")

    def schedule():
        plain = world.propose("doctor_a", "a", "cetirizine", 10, 1).json()
        return world.client.post(
            f"/patients/{world.patient_ids['a']}/schedules",
            json={"prescription_ids": [plain["id"]], "start_date": "2027-01-11"},
            headers=doctor,
        ).json()

    approved = schedule()
    world.client.post(f"/schedules/{approved['id']}/approve", headers=doctor)
    draft = schedule()
    hour = next(HOURS)
    appointment = world.book("patient_a", world.add_slot(hours=hour)).json()
    with world.session() as session:
        doctor_b = session.scalar(select(Doctor.id).join(User).where(User.login == "doctor_b"))
    return {
        "doctor_id": doctor_b,
        "appointment_id": appointment["id"],
        "slot_id": world.add_slot(hours=hour + 1),
        "entry_id": entry_id,
        "approved_id": approved["id"],
        "draft_id": draft["id"],
        "item_id": draft["items"][0]["id"],
        "plain_id": world.propose("doctor_a", "a", "salbutamol", 4, 3).json()["id"],
        "visit_id": visit["id"],
        "patient_id": world.patient_ids["a"],
        "prescription_id": created["id"],
        "alert_id": created["alerts"][0]["id"],
    }


def call(world, method, path, caller):
    ids = fixture_ids(world)
    headers = world.headers(caller) if caller else {}
    body = None
    if path == "/auth/login":
        body = {"login": caller or "admin", "password": world.password}
    if path.endswith("/prescriptions"):
        body = {
            "drug_id": world.drug_ids["paracetamol"],
            "dose_mg": 500,
            "times_per_day": 3,
            "duration_days": 5,
        }
    if path.endswith(("/visits", "/versions")) and method == "post":
        body = {"note": "Complaints of headache"}
    if path.endswith("/entities"):
        body = {"entities": [{"verdict": "confirm", "kind": "note", "title": "Smokes"}]}
    if path.endswith("/decision"):
        body = {"action": "accept_risk", "comment": "Benefit outweighs the risk"}
    profile = {"full_name": "Test Person", "birth_date": "2001-02-03", "sex": "f"}
    if path == "/auth/register":
        # a new person every time, so that the answer does not depend on the order of callers
        number = uuid4().int % 10**9
        body = profile | {
            "phone": f"+77{number:09d}",
            "login": f"new{number}",
            "password": world.password,
        }
    if path.endswith("/profile"):
        body = profile | {"phone": "+77010000000"}
    if path.endswith(("/history", "/{entry_id}")) and method == "post":
        body = {"kind": "note", "title": "Sleeps badly"}
    if path.endswith("/review"):
        body = {"verdict": "confirm"}
    new_time = {"starts_at": (datetime.now(UTC) + timedelta(hours=next(HOURS))).isoformat()}
    if path == "/slots":
        body = {"slots": [new_time | {"duration_minutes": 30}]}
    if path == "/slots/{slot_id}":
        body = new_time | {"duration_minutes": 30}
    if path.endswith("/activation"):
        body = {"active": True}
    if path.endswith("/questionnaire"):
        body = {"complaints": "Headache"}
    if path.endswith("/schedules"):
        body = {"prescription_ids": [ids["plain_id"]], "start_date": "2027-01-11"}
    if path.endswith("/times"):
        body = {"item_id": ids["item_id"], "times": ["09:00"]}
    if path.endswith("/stop"):
        ids["entry_id"] = world.add_entry("a", "medication", "Омепразол", "omeprazole")
    # Reading uses the approved schedule, changing uses the draft.
    schedule_id = ids["approved_id"] if method == "get" else ids["draft_id"]
    url = path.format(**ids, schedule_id=schedule_id)
    if path == "/icd10":
        url += "?query=I10"
    if path == "/appointments":
        url += "?day=2027-01-11&days=7"
    return world.client.request(method, url, headers=headers, json=body)


def test_the_matrix_lists_every_endpoint(world):
    paths = world.client.app.openapi()["paths"]
    endpoints = {(method, path) for path, methods in paths.items() for method in methods}

    assert endpoints == set(MATRIX), "add new endpoints to the permission matrix"


@pytest.mark.parametrize(("method", "path"), MATRIX)
def test_only_the_permitted_callers_succeed(world, method, path):
    for caller in CALLERS:
        status = call(world, method, path, caller).status_code
        if caller in MATRIX[method, path]:
            assert status in (200, 201, 204), (caller, status)
        else:
            assert status == (401 if caller is None else 403), (caller, status)


def test_a_missing_record_looks_like_a_forbidden_one(world):
    response = world.client.get("/patients/999999", headers=world.headers("doctor_a"))

    assert response.status_code == 403


def test_opening_a_record_by_a_doctor_is_journalled(world):
    url = f"/patients/{world.patient_ids['a']}"
    world.client.get(url, headers=world.headers("patient_a"))
    world.client.get(url, headers=world.headers("doctor_a"))

    with world.session() as session:
        opened = session.scalars(select(AuditEvent).where(AuditEvent.action == "open_record")).all()
    assert [(e.role, e.object_type, e.object_id) for e in opened] == [
        ("doctor", "patient", world.patient_ids["a"])
    ]
