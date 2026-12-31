"""The PDF of an approved schedule (FR-34, UC-21)."""

import io
from datetime import UTC, date, datetime

import pytest
from pypdf import PdfReader
from sqlalchemy import select
from test_schedules import START, accept, approve, draft, prescribe

from app import models as m
from app.schedule_pdf import MEAL_LABEL, Line, Sheet, by_time, dose, render
from app.scheduling import Meal

A4 = (595, 842)


def line(drug="Амоксициллин", times=("08:30", "19:30"), **changes):
    values = {
        "dose_mg": 500,
        "meal": Meal.AFTER,
        "substance": "amoxicillin",
        "start": date(2027, 1, 11),
        "end": date(2027, 1, 15),
    }
    return Line(drug=drug, times=times, **(values | changes))


def sheet(*lines, **changes):
    values = {
        "schedule_id": 12,
        "clinic": "Клиника",
        "city": "Астана",
        "patient_id": 204,
        "patient": "Тестова Әйгерім Қайратқызы",
        "birth_date": date(2004, 3, 9),
        "doctor": "Тестов Ерлан Маратұлы",
        "specialty": "терапевт",
        "approved_on": date(2027, 1, 10),
    }
    return Sheet(lines=lines, **(values | changes))


def read(document):
    reader = PdfReader(io.BytesIO(document))
    text = " ".join(" ".join(page.extract_text() for page in reader.pages).split())
    return reader, text


def export(world, schedule_id, login="doctor_a"):
    return world.client.get(f"/schedules/{schedule_id}/pdf", headers=world.headers(login))


def approved(world, *prescriptions):
    schedule = draft(world, *prescriptions).json()
    assert approve(world, schedule["id"]).status_code == 200
    return schedule["id"]


def test_the_sheet_has_every_element_of_the_requirement_on_one_a4_page():
    reader, text = read(render(sheet(line())))

    [page] = reader.pages
    assert (round(page.mediabox.width), round(page.mediabox.height)) == A4
    # patient identifier, medicine, dose, schedule and date, also in Kazakh letters
    for part in (
        "Тестова Әйгерім Қайратқызы",
        "Номер пациента: 204",
        "09.03.2004",
        "Тестов Ерлан Маратұлы Терапевт",
        "Утверждено: 10.01.2027",
        "Амоксициллин amoxicillin",
        "500 мг",
        "08:30",
        "19:30",
        "после еды",
        "с 11.01.2027 по 15.01.2027, 5 дн.",
    ):
        assert part in text, part


def test_a_usual_regimen_fits_on_one_page():
    lines = [
        line(),
        line("Омепразол", ("07:30",), note="запивать водой"),
        line("Цетиризин", ("22:00",)),
        line("Парацетамол", ("08:30", "13:30", "19:30")),
    ]

    assert len(read(render(sheet(*lines)))[0].pages) == 1


def test_the_font_is_inside_the_file():
    reader, _ = read(render(sheet(line())))

    fonts = reader.pages[0]["/Resources"]["/Font"].values()
    assert fonts
    for font in fonts:
        [descendant] = font.get_object()["/DescendantFonts"]
        assert "/FontFile2" in descendant.get_object()["/FontDescriptor"].get_object()


def test_a_long_regimen_continues_on_the_next_page_without_losing_a_medicine():
    lines = [line(f"Препарат {number:02d}", note="запить стаканом воды") for number in range(1, 21)]

    reader, text = read(render(sheet(*lines)))

    assert len(reader.pages) > 1
    for number in range(1, 21):
        # once in the list of medicines and once at each of the two times
        assert text.count(f"Препарат {number:02d}") == 3
    assert f"Страница {len(reader.pages)} из {len(reader.pages)}" in text


def test_medicines_taken_at_one_time_stand_together_in_time_order():
    first, second = line("A", ("08:30", "19:30")), line("B", ("07:30", "19:30"))

    assert by_time((first, second)) == [
        ("07:30", [second]),
        ("08:30", [first]),
        ("19:30", [first, second]),
    ]


@pytest.mark.parametrize(
    ("milligrams", "text"),
    [(500, "500 мг"), (12.5, "12,5 мг"), (0.025, "0,025 мг"), (1000.0, "1000 мг")],
)
def test_a_dose_is_printed_without_rounding(milligrams, text):
    assert dose(milligrams) == text


def test_every_meal_relation_has_words():
    assert set(MEAL_LABEL) == set(Meal)


def test_the_doctor_exports_the_approved_schedule(world):
    with world.session() as session:
        for name, brand in (("Флемоксин", True), ("амоксициллин", False)):
            row = m.DrugName(drug_id=world.drug_ids["amoxicillin"], name=name, is_brand=brand)
            session.add(row)
        session.commit()
    amoxicillin = prescribe(world, "amoxicillin", 500, 3, 5, intake_condition="after food")
    cetirizine = prescribe(world, "cetirizine", 2.5, 1, 7)
    schedule_id = approved(world, amoxicillin, cetirizine)

    response = export(world, schedule_id)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    expected = f'attachment; filename="medguard-schedule-{schedule_id}.pdf"'
    assert response.headers["content-disposition"] == expected
    _, text = read(response.content)
    for part in (
        "Clinic a",
        "Patient a",
        "Doctor a Therapist",
        "Амоксициллин amoxicillin",
        "08:30",
        "13:30",
        "19:30",
        "cetirizine",
        "2,5 мг",
    ):
        assert part in text, part
    assert "Флемоксин" not in text  # no brand was prescribed


def test_words_of_the_doctor_that_were_not_understood_are_printed(world):
    prescription = prescribe(world, "cetirizine", intake_condition="запить стаканом воды")
    relations = {str(prescription["id"]): "bedtime"}
    schedule = draft(world, prescription, relations=relations).json()
    approve(world, schedule["id"])

    _, text = read(export(world, schedule["id"]).content)

    assert "перед сном запить стаканом воды" in text


def test_the_date_of_approval_is_the_local_one(world):
    schedule_id = approved(world, prescribe(world, "cetirizine"))
    with world.session() as session:
        # 02:30 on the 11th in Kazakhstan
        schedule = session.get(m.Schedule, schedule_id)
        schedule.approved_at = datetime(2027, 1, 10, 21, 30, tzinfo=UTC)
        session.commit()

    _, text = read(export(world, schedule_id).content)

    assert "Утверждено: 11.01.2027" in text


def test_a_draft_and_a_replaced_schedule_are_not_exported(world):
    first = draft(world, prescribe(world, "cetirizine")).json()["id"]
    assert export(world, first).status_code == 409

    approve(world, first)
    assert export(world, first).status_code == 200
    second = approved(world, prescribe(world, "salbutamol", 4, 3))

    assert export(world, first).status_code == 409
    assert export(world, second).status_code == 200


def test_a_later_critical_alert_stops_the_export_until_it_is_decided(world):
    prescription = prescribe(world, "amoxicillin", 500, 2)
    schedule_id = approved(world, prescription)
    world.add_entry("a", "allergy", "Пенициллины", "amoxicillin")
    [alert] = draft(world, prescription).json()["blocking_alerts"]

    assert export(world, schedule_id).status_code == 409
    accept(world, alert["id"])

    accepted = export(world, schedule_id)
    assert accepted.status_code == 200
    # The sheet is for the patient: nothing about the alert or the doctor's reason.
    _, text = read(accepted.content)
    assert alert["mechanism"] not in text and "Benefit" not in text


def test_a_cancelled_prescription_is_not_exported(world):
    prescription = prescribe(world, "amoxicillin", 500, 2)
    schedule_id = approved(world, prescription)
    world.add_entry("a", "allergy", "Пенициллины", "amoxicillin")
    [alert] = draft(world, prescription).json()["blocking_alerts"]
    decision = world.client.post(
        f"/alerts/{alert['id']}/decision",
        json={"action": "cancel"},
        headers=world.headers("doctor_a"),
    )
    assert decision.status_code in (200, 201)

    assert export(world, schedule_id).status_code == 409


def test_only_a_successful_export_is_journalled(world):
    schedule_id = draft(world, prescribe(world, "cetirizine")).json()["id"]
    export(world, schedule_id)
    approve(world, schedule_id)
    export(world, schedule_id)
    assert export(world, schedule_id, "patient_a").status_code == 403
    assert export(world, 999999).status_code == 403

    with world.session() as session:
        query = select(m.AuditEvent).where(m.AuditEvent.action == "export_schedule")
        [event] = session.scalars(query).all()
    assert (event.role, event.object_type, event.object_id) == ("doctor", "schedule", schedule_id)


def test_the_start_date_is_the_one_of_the_schedule(world):
    schedule_id = approved(world, prescribe(world, "cetirizine"))

    _, text = read(export(world, schedule_id).content)

    year, month, day_ = START.split("-")
    assert f"с {day_}.{month}.{year}" in text
