import csv
import io
from datetime import UTC, datetime, timedelta

import pytest

from app.api.slots import LOCAL

LOGINS, EVENTS = "/admin/journal/logins", "/admin/journal/events"


def read(world, headers, url, **params):
    response = world.client.get(url, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_ten_scripted_sign_ins_with_three_failures_appear_correctly(world):
    admin = world.headers("admin")
    started = datetime.now(UTC)
    script = [
        ("doctor_a", True),
        ("doctor_a", False),
        ("patient_a", True),
        ("patient_b", True),
        ("doctor_b", False),
        ("doctor_b", True),
        ("patient_a", True),
        ("nobody", False),
        ("doctor_a", True),
        ("patient_b", True),
    ]
    for login, good in script:
        world.sign_in(login, None if good else "wrong password")

    rows = read(world, admin, LOGINS)[:10][::-1]

    assert [r["result"] for r in rows] == ["success" if good else "failure" for _, good in script]
    assert sum(r["result"] == "failure" for r in rows) == 3
    roles = [None if who == "nobody" else who.split("_")[0] for who, _ in script]
    assert [r["role"] for r in rows] == roles
    times = [datetime.fromisoformat(r["time"]) for r in rows]
    # the database stamps the time, and its clock may differ slightly from this one
    slack = timedelta(seconds=5)
    assert times == sorted(times)
    assert all(started - slack <= t <= datetime.now(UTC) + slack for t in times)
    # one tag per account, stable between rows, and none for an unknown login
    tags = {}
    for (who, _), row in zip(script, rows, strict=True):
        tags.setdefault(who, set()).add(row["user"])
    assert tags.pop("nobody") == {None}
    assert all(len(found) == 1 for found in tags.values())
    assert len({next(iter(found)) for found in tags.values()}) == len(tags)
    assert not any("doctor" in r["user"] or "patient" in r["user"] for r in rows if r["user"])


def test_twenty_actions_make_twenty_entries_without_clinical_content(world):
    admin = world.headers("admin")
    before = len(read(world, admin, EVENTS))
    doctor = world.headers("doctor_a")  # 1
    base = f"/patients/{world.patient_ids['a']}"
    client = world.client
    visit = client.post(  # 2
        base + "/visits", json={"note": "Секретная жалоба на мигрень"}, headers=doctor
    ).json()
    client.post(  # 3, 4
        f"/visits/{visit['id']}/entities",
        json={
            "entities": [
                {"verdict": "confirm", "kind": "condition", "title": "Гастрит", "code": "K29.5"},
                {
                    "verdict": "confirm",
                    "kind": "medication",
                    "title": "Варфарин",
                    "drug_id": world.drug_ids["warfarin"],
                },
            ]
        },
        headers=doctor,
    )
    for _ in range(8):  # 5 to 12
        client.get(base, headers=doctor)
    for ingredient in ("ibuprofen", "naproxen", "diclofenac", "paracetamol"):  # 13 to 16
        body = {
            "drug_id": world.drug_ids[ingredient],
            "dose_mg": 400,
            "times_per_day": 2,
            "duration_days": 3,
        }
        proposal = client.post(base + "/prescriptions", json=body, headers=doctor).json()
        if ingredient == "ibuprofen":
            alert = proposal["alerts"][0]["id"]
    client.post(  # 17
        f"/alerts/{alert}/decision",
        json={"action": "accept_risk", "comment": "Контроль МНО"},
        headers=doctor,
    )
    client.get(f"/visits/{visit['id']}", headers=doctor)  # 18
    client.get(base + "/history", headers=doctor)  # 19
    client.post("/auth/logout", headers=doctor)  # 20

    response = client.get(EVENTS, headers=admin)
    rows = response.json()

    assert len(rows) - before == 20
    assert all(set(r) == {"time", "user", "role", "action", "object_type", "result"} for r in rows)
    assert "accept_risk" in {r["action"] for r in rows}
    for secret in ("мигрень", "Гастрит", "K29", "Варфарин", "warfarin", "ibuprofen", "МНО"):
        assert secret not in response.text


def test_filters_by_role_result_clinic_and_date(world):
    admin = world.headers("admin")
    world.sign_in("doctor_a")
    world.sign_in("doctor_b", "wrong password")
    world.sign_in("patient_a")
    today = datetime.now(LOCAL).date()

    def found(**params):
        return [(r["role"], r["result"]) for r in read(world, admin, LOGINS, **params)]

    assert found(role="doctor") == [("doctor", "failure"), ("doctor", "success")]
    assert found(result="failure") == [("doctor", "failure")]
    clinic_a = read(world, admin, "/admin/statistics")["clinics"][0]["clinic_id"]
    assert found(clinic_id=clinic_a) == [("patient", "success"), ("doctor", "success")]
    assert found(clinic_id=clinic_a, role="doctor") == [("doctor", "success")]
    assert len(found(date_from=today, date_to=today)) == 4
    assert found(date_to=today - timedelta(days=1)) == []
    assert found(date_from=today + timedelta(days=1)) == []
    assert len(found(limit=2)) == 2 and found(limit=2, offset=2) == found()[2:]


@pytest.mark.parametrize("url", [LOGINS, EVENTS])
def test_the_csv_has_the_same_rows_and_columns_as_the_screen(world, url):
    admin = world.headers("admin")
    world.sign_in("doctor_a")
    world.sign_in("doctor_a", "wrong password")
    screen = read(world, admin, url, role="doctor")

    response = world.client.get(url + ".csv", params={"role": "doctor"}, headers=admin)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["X-Session-Token"]
    exported = list(csv.DictReader(io.StringIO(response.text)))
    assert list(exported[0]) == list(screen[0])
    assert exported == [{k: "" if v is None else v for k, v in row.items()} for row in screen]


def test_an_export_is_journalled(world):
    admin = world.headers("admin")

    world.client.get(LOGINS + ".csv", headers=admin)

    latest = read(world, admin, EVENTS)[0]
    assert (latest["action"], latest["object_type"], latest["role"]) == (
        "export_journal",
        "login_journal",
        "administrator",
    )


@pytest.mark.parametrize(
    "params", [{"role": "nurse"}, {"result": "maybe"}, {"limit": 0}, {"date_from": "yesterday"}]
)
def test_a_bad_filter_is_rejected(world, params):
    response = world.client.get(LOGINS, params=params, headers=world.headers("admin"))

    assert response.status_code == 422
