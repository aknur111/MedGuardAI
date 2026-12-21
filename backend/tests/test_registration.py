import pytest
from sqlalchemy import select

from app import models as m


def person(**changes):
    return {
        "login": "aigerim",
        "password": "a-long-test-password",
        "full_name": "Айгерим Тестова",
        "birth_date": "1999-04-05",
        "sex": "f",
        "phone": "+7 (701) 123-45-67",
    } | changes


def register(world, **changes):
    return world.client.post("/auth/register", json=person(**changes))


def test_a_new_person_registers_and_is_signed_in_with_a_profile(world):
    response = register(world)

    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "patient"
    headers = world.bearer(body["access_token"])
    me = world.client.get("/auth/me", headers=headers).json()
    assert me["patient_id"] == body["patient_id"]
    card = world.client.get(f"/patients/{body['patient_id']}", headers=headers).json()
    assert card["full_name"] == "Айгерим Тестова" and card["phone"] == "+77011234567"
    assert card["clinic_id"] is None


def test_the_password_is_stored_hashed_and_works_for_sign_in(world):
    register(world)

    assert world.sign_in("aigerim", "a-long-test-password").status_code == 200
    with world.session() as session:
        stored = session.scalar(select(m.User).where(m.User.login == "aigerim"))
        assert stored.password_hash.startswith("$argon2id$")


@pytest.mark.parametrize(
    "second",
    [
        {"phone": "+77019999999"},  # same login
        {"login": "another", "phone": "8 701 123 45 67"},  # same phone written differently
    ],
)
def test_a_duplicate_profile_is_rejected(world, second):
    register(world)

    response = register(world, **second)

    assert response.status_code == 409
    with world.session() as session:
        assert len(session.scalars(select(m.Patient)).all()) == 3  # two seeded and one new


def test_a_phone_stored_with_spaces_counts_as_taken(world):
    with world.session() as session:
        session.get(m.Patient, world.patient_ids["a"]).phone = "+7 700 000 00 01"
        session.commit()

    assert register(world, phone="+77000000001").status_code == 409


@pytest.mark.parametrize(
    "bad",
    [
        {"password": "short"},
        {"login": "a b"},
        {"login": "ab"},
        {"full_name": "  "},
        {"birth_date": "1850-01-01"},
        {"birth_date": "2999-01-01"},
        {"sex": "x"},
        {"phone": "12345"},
        {"phone": "call me"},
    ],
)
def test_bad_data_are_rejected_and_nothing_is_created(world, bad):
    assert register(world, **bad).status_code == 422
    with world.session() as session:
        assert session.scalar(select(m.User).where(m.User.login == "aigerim")) is None


def test_registration_and_profile_changes_are_journalled(world):
    body = register(world).json()
    headers = world.bearer(body["access_token"])
    changed = {k: v for k, v in person(full_name="Айгерим Новая").items()}
    del changed["login"], changed["password"]

    response = world.client.post(
        f"/patients/{body['patient_id']}/profile", json=changed, headers=headers
    )

    assert response.status_code == 200 and response.json()["full_name"] == "Айгерим Новая"
    with world.session() as session:
        events = session.scalars(select(m.AuditEvent).order_by(m.AuditEvent.id)).all()
    assert [(e.action, e.object_id) for e in events] == [
        ("register", body["patient_id"]),
        ("profile_change", body["patient_id"]),
    ]


def test_the_profile_cannot_take_another_patients_phone(world):
    register(world)
    changed = {k: v for k, v in person().items() if k not in ("login", "password")}

    response = world.client.post(
        f"/patients/{world.patient_ids['a']}/profile",
        json=changed,
        headers=world.headers("patient_a"),
    )

    assert response.status_code == 409


def test_a_new_patient_cannot_reach_other_patients(world):
    headers = world.bearer(register(world).json()["access_token"])

    for letter in "ab":
        url = f"/patients/{world.patient_ids[letter]}"
        assert world.client.get(url, headers=headers).status_code == 403
