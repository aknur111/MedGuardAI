import pytest
from sqlalchemy import func, select

from app import models as m


def get(world, url, login="admin", **params):
    return world.client.get(url, params=params, headers=world.headers(login))


def doctor_id(world, login):
    with world.session() as session:
        return session.scalar(select(m.Doctor.id).join(m.User).where(m.User.login == login))


def activate(world, login, active, caller="admin"):
    url = f"/admin/doctors/{doctor_id(world, login)}/activation"
    return world.client.post(url, json={"active": active}, headers=world.headers(caller))


def test_the_counts_equal_the_database_counts(world):
    world.add_colleague()
    world.sign_in("doctor_a")

    body = get(world, "/admin/statistics").json()

    assert body["clinics_total"] == 2
    first, second = body["clinics"]
    # clinic A: two doctors and one patient account; clinic B: one doctor and one patient
    assert (first["name"], first["doctors"], first["active_users"]) == ("Clinic a", 2, 3)
    assert (second["name"], second["doctors"], second["active_users"]) == ("Clinic b", 1, 2)
    assert first["signed_in_30_days"] == 1 and second["signed_in_30_days"] == 0


def test_a_patient_booked_in_a_clinic_counts_there(world):
    world.book("patient_a", world.add_slot("doctor_b"))

    first, second = get(world, "/admin/statistics").json()["clinics"]

    assert (first["active_users"], second["active_users"]) == (2, 3)


def test_each_clinic_shows_exactly_its_doctors(world):
    world.add_colleague()

    body = get(world, "/admin/clinics").json()

    assert [(c["name"], sorted(d["name"] for d in c["doctors"])) for c in body] == [
        ("Clinic a", ["Doctor a", "doctor_a2"]),
        ("Clinic b", ["Doctor b"]),
    ]
    assert set(body[0]["doctors"][0]) == {"doctor_id", "name", "specialty", "active"}


def test_a_deactivated_doctor_cannot_sign_in_and_loses_the_open_session(world):
    open_session = world.headers("doctor_a")

    response = activate(world, "doctor_a", False)

    assert response.status_code == 200 and response.json()["active"] is False
    assert world.sign_in("doctor_a").status_code == 401
    assert world.client.get("/auth/me", headers=open_session).status_code == 401


def test_reactivation_lets_the_doctor_sign_in_again_but_not_with_the_old_token(world):
    old = world.headers("doctor_a")
    activate(world, "doctor_a", False)

    assert activate(world, "doctor_a", True).json()["active"] is True

    assert world.sign_in("doctor_a").status_code == 200
    assert world.client.get("/auth/me", headers=old).status_code == 401


def test_deactivation_changes_no_record_and_hides_the_free_slots(world):
    visit = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        json={"note": "Приём"},
        headers=world.headers("doctor_a"),
    ).json()
    world.add_slot("doctor_a")

    def counts():
        with world.session() as session:
            return [
                session.scalar(select(func.count()).select_from(table))
                for table in (m.Visit, m.Slot, m.Doctor, m.Patient, m.User)
            ]

    before = counts()
    activate(world, "doctor_a", False)

    assert counts() == before
    with world.session() as session:
        assert session.get(m.Visit, visit["id"]).note == "Приём"
    assert get(world, "/slots/free", login="patient_a").json() == []


def test_activation_is_journalled_once_per_change(world):
    activate(world, "doctor_a", False)
    activate(world, "doctor_a", False)  # nothing changes
    activate(world, "doctor_a", True)

    with world.session() as session:
        actions = session.scalars(
            select(m.AuditEvent.action)
            .where(m.AuditEvent.action.like("%account"))
            .order_by(m.AuditEvent.id)
        ).all()
    assert actions == ["deactivate_account", "activate_account"]


@pytest.mark.parametrize("login", ["doctor_a", "patient_a"])
def test_only_the_administrator_switches_accounts(world, login):
    assert activate(world, "doctor_b", False, caller=login).status_code == 403


def test_only_doctor_accounts_can_be_switched(world):
    response = world.client.post(
        "/admin/doctors/999999/activation", json={"active": False}, headers=world.headers("admin")
    )

    assert response.status_code == 404
