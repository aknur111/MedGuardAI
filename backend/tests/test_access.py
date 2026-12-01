"""Permission matrix: every endpoint is called by every role and without a session."""

import pytest
from sqlalchemy import select

from app.models import AuditEvent

CALLERS = [None, "admin", "doctor_a", "doctor_b", "patient_a", "patient_b"]
EVERYONE = set(CALLERS)
SIGNED_IN = EVERYONE - {None}

# (method, path in the API schema): callers that may use it.
MATRIX = {
    ("get", "/health"): EVERYONE,
    ("post", "/auth/login"): EVERYONE,
    ("post", "/auth/logout"): SIGNED_IN,
    ("get", "/auth/me"): SIGNED_IN,
    # The record of patient A, who belongs to clinic A.
    ("get", "/patients/{patient_id}"): {"doctor_a", "patient_a"},
}


def call(world, method, path, caller):
    headers = world.headers(caller) if caller else {}
    body = None
    if path == "/auth/login":
        body = {"login": caller or "admin", "password": world.password}
    url = path.format(patient_id=world.patient_ids["a"])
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
            assert status in (200, 204), (caller, status)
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
