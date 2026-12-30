import pytest
from sqlalchemy import select

from app import models as m


@pytest.fixture
def visit(world):
    response = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        json={"note": "Аллергия на пенициллины, принимает варфарин"},
        headers=world.headers("doctor_a"),
    )
    return response.json()["id"]


def send(world, visit_id, *entities, login="doctor_a"):
    return world.client.post(
        f"/visits/{visit_id}/entities",
        json={"entities": list(entities)},
        headers=world.headers(login),
    )


def entity(verdict="confirm", kind="allergy", title="Пенициллины", **extra):
    return {"verdict": verdict, "kind": kind, "title": title, **extra}


def history(world):
    with world.session() as session:
        query = select(m.HistoryEntry).where(m.HistoryEntry.patient_id == world.patient_ids["a"])
        return session.scalars(query.order_by(m.HistoryEntry.id)).all()


def test_writing_a_note_alone_puts_nothing_into_the_history(world, visit):
    assert history(world) == []
    assert world.propose("doctor_a", "a", "amoxicillin").json()["alerts"] == []


def test_a_confirmed_entity_enters_the_history_and_the_safety_check(world, visit):
    drug_id = world.drug_ids["amoxicillin"]

    response = send(world, visit, entity(drug_id=drug_id))

    assert response.status_code == 201
    assert [e["source"] for e in response.json()["saved"]] == ["visit_record"]
    [stored] = history(world)
    assert (stored.title, stored.status, stored.visit_id) == ("Пенициллины", "active", visit)
    assert stored.confirmed_by is not None
    alerts = world.propose("doctor_a", "a", "amoxicillin").json()["alerts"]
    assert [a["level"] for a in alerts] == ["critical"]


def test_a_rejected_entity_stays_out_of_the_history_and_the_check(world, visit):
    response = send(world, visit, entity("reject", drug_id=world.drug_ids["amoxicillin"]))

    assert response.json() == {"saved": [], "already_in_history": [], "rejected": 1}
    assert history(world) == []
    assert world.propose("doctor_a", "a", "amoxicillin").json()["alerts"] == []


def test_an_edited_entity_is_stored_with_the_doctors_values(world, visit):
    send(
        world,
        visit,
        entity(
            "edit",
            kind="medication",
            title="Варфарин 5 мг",
            drug_id=world.drug_ids["warfarin"],
            details="1 раз в день",
        ),
    )

    [stored] = history(world)
    assert (stored.title, stored.details) == ("Варфарин 5 мг", "1 раз в день")
    assert stored.drug_id == world.drug_ids["warfarin"]


def test_the_saved_entities_are_returned_with_the_visit(world, visit):
    send(
        world,
        visit,
        entity(kind="condition", title="Хронический гастрит", code="K29.5"),
        entity("reject", kind="condition", title="Гипертензия", code="I10"),
    )

    detail = world.client.get(f"/visits/{visit}", headers=world.headers("doctor_a")).json()

    assert [(e["title"], e["code"]) for e in detail["entries"]] == [
        ("Хронический гастрит", "K29.5")
    ]


def test_a_medicine_without_a_substance_is_kept_and_flagged_never_dropped(world, visit):
    response = send(world, visit, entity(kind="medication", title="травяной сбор"))

    assert [e["mapped"] for e in response.json()["saved"]] == [False]
    body = world.propose("doctor_a", "a", "paracetamol").json()
    assert body["summary"] == "insufficient_data"


def test_sending_the_same_entity_again_does_not_duplicate_it(world, visit):
    item = entity(drug_id=world.drug_ids["amoxicillin"])
    send(world, visit, item)

    again = send(world, visit, item, item)

    assert again.json()["saved"] == []
    assert len(again.json()["already_in_history"]) == 2
    assert len(history(world)) == 1


def test_a_changed_dose_is_a_new_entry(world, visit):
    base = {"kind": "medication", "title": "Варфарин", "drug_id": world.drug_ids["warfarin"]}
    send(world, visit, entity(**base, details="5 мг"))
    send(world, visit, entity(**base, details="2,5 мг"))

    assert [e.details for e in history(world)] == ["5 мг", "2,5 мг"]


@pytest.mark.parametrize(
    "bad",
    [
        {"title": "  "},
        {"code": "29.5"},
        {"code": "k29.5"},
        {"kind": "diagnosis"},
        {"verdict": "maybe"},
        {"drug_id": 999999},
    ],
)
def test_a_bad_entity_rejects_the_whole_request(world, visit, bad):
    response = send(world, visit, entity(title="Первая"), {**entity(), **bad})

    assert response.status_code == 422
    assert history(world) == []


def test_an_empty_list_is_rejected(world, visit):
    assert send(world, visit).status_code == 422


@pytest.mark.parametrize("login", ["doctor_b", "patient_a", "admin"])
def test_only_the_author_can_confirm(world, visit, login):
    assert send(world, visit, entity(), login=login).status_code == 403
    assert history(world) == []


def test_every_verdict_is_journalled(world, visit):
    send(
        world,
        visit,
        entity("confirm", title="a"),
        entity("edit", title="b"),
        entity("reject", title="c"),
    )

    with world.session() as session:
        events = session.scalars(
            select(m.AuditEvent)
            .where(m.AuditEvent.action.like("%_entity"))
            .order_by(m.AuditEvent.id)
        ).all()
    first, second = history(world)
    assert [(e.action, e.object_type, e.object_id) for e in events] == [
        ("confirm_entity", "history_entry", first.id),
        ("edit_entity", "history_entry", second.id),
        ("reject_entity", "visit", visit),
    ]


def test_a_medicine_typed_by_hand_gets_its_substance_from_the_name(world, visit):
    with world.session() as session:
        session.add(m.DrugName(drug_id=world.drug_ids["ibuprofen"], name="Нурофен", is_brand=True))
        session.commit()

    response = send(world, visit, entity(kind="medication", title="Нурофен 200 мг"))

    saved = response.json()["saved"]
    assert [e["mapped"] for e in saved] == [True]
    with world.session() as session:
        entry = session.get(m.HistoryEntry, saved[0]["id"])
        assert session.get(m.Drug, entry.drug_id).ingredient == "ibuprofen"


def test_an_allergy_to_a_group_typed_by_hand_carries_the_group(world, visit):
    response = send(world, visit, entity(kind="allergy", title="Пенициллины"))

    with world.session() as session:
        entry = session.get(m.HistoryEntry, response.json()["saved"][0]["id"])
        assert session.get(m.Drug, entry.drug_id).drug_class == "penicillin"


def test_a_diagnosis_typed_by_hand_gets_its_icd10_code(world, visit):
    response = send(world, visit, entity(kind="condition", title="Острый тонзиллит"))

    assert response.json()["saved"][0]["code"] == "J03.9"
    body = world.propose("doctor_a", "a", "paracetamol").json()
    assert "diagnosis has no ICD-10 code" not in str(body)


def test_a_code_or_medicine_chosen_by_the_doctor_is_kept(world, visit):
    response = send(world, visit, entity(kind="condition", title="Острый тонзиллит", code="J35.0"))

    assert response.json()["saved"][0]["code"] == "J35.0"
