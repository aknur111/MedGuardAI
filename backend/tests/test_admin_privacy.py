"""FR-02: nothing the administrator can read holds personal or clinical data."""

import json

from app import models as m

FORBIDDEN_FIELDS = {
    "patient",
    "patient_id",
    "full_name",
    "birth_date",
    "sex",
    "phone",
    "details",
    "title",
    "note",
    "comment",
    "complaints",
    "drug",
    "diagnosis",
    "object_id",
    "login",
    "user_id",
}


def keys_of(value):
    if isinstance(value, dict):
        return set(value) | {k for item in value.values() for k in keys_of(item)}
    if isinstance(value, list):
        return {k for item in value for k in keys_of(item)}
    return set()


def test_every_admin_endpoint_is_free_of_personal_and_clinical_data(world):
    with world.session() as session:
        patient = session.get(m.Patient, world.patient_ids["a"])
        patient.full_name, patient.phone = "Секретова Пациентка", "+77019998877"
        session.commit()
    world.add_entry("a", "condition", "Эпилепсия секретная", code="G40.9")
    world.add_entry("a", "medication", "Варфарин", "warfarin")
    doctor = world.headers("doctor_a")
    base = f"/patients/{world.patient_ids['a']}"
    world.client.post(base + "/visits", json={"note": "Тайная заметка"}, headers=doctor)
    world.propose("doctor_a", "a", "ibuprofen", 400, 3)
    world.book("patient_a", world.add_slot())
    secrets_of_patients = [
        "Секретова",
        "77019998877",
        "Эпилепсия",
        "G40",
        "Варфарин",
        "warfarin",
        "ibuprofen",
        "Тайная",
        "patient_a",
    ]
    admin = world.headers("admin")
    paths = world.client.app.openapi()["paths"]
    readable = [
        path for path, methods in paths.items() if path.startswith("/admin") and "get" in methods
    ]
    assert len(readable) == 6, "check new admin endpoints here"

    for path in readable:
        response = world.client.get(path, headers=admin)
        assert response.status_code == 200
        for secret in secrets_of_patients:
            assert secret not in response.text, (path, secret)
        if path.endswith(".csv"):
            assert not FORBIDDEN_FIELDS & set(response.text.splitlines()[0].split(",")), path
        else:
            assert not FORBIDDEN_FIELDS & keys_of(json.loads(response.text)), path
