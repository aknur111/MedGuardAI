import sys
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data"))

import generate_synthetic  # noqa: E402

FINGERPRINT = """
select md5(string_agg(row, '|' order by row)) from (
    select concat_ws(',', 'p', id, clinic_id, full_name, birth_date, sex) as row from patients
    union all
    select concat_ws(',', 'h', id, patient_id, kind, code, drug_id, title, details, source,
                     confirmed_by) from history_entries
    union all
    select concat_ws(',', 's', id, doctor_id, starts_at) from slots
    union all
    select concat_ws(',', 'a', id, slot_id, patient_id) from appointments
) rows
"""


def generate(url, alembic_config, seed, patients=120):
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    engine = create_engine(url)
    with Session(engine) as session:
        generate_synthetic.build(
            session,
            seed=seed,
            patients=patients,
            start=generate_synthetic.DEFAULT_START,
            password_hash="not-a-real-hash",
        )
        session.commit()
    return engine


@pytest.fixture
def engine(database_url, alembic_config):
    command.upgrade(alembic_config, "head")
    engine = generate(database_url, alembic_config, seed=7)
    yield engine
    engine.dispose()


def scalar(engine, query):
    with engine.connect() as connection:
        return connection.execute(text(query)).scalar_one()


def test_same_seed_gives_the_same_data(engine, database_url, alembic_config):
    first = scalar(engine, FINGERPRINT)
    again = generate(database_url, alembic_config, seed=7)
    other = scalar(again, FINGERPRINT)
    changed = generate(database_url, alembic_config, seed=8)

    assert first == other
    assert scalar(changed, FINGERPRINT) != first


def test_every_patient_has_a_chronic_condition_and_two_medicines(engine):
    missing = scalar(
        engine,
        """
        select count(*) from patients p where
          (select count(*) from history_entries h
             where h.patient_id = p.id and h.kind = 'condition') < 1
          or (select count(*) from history_entries h
             where h.patient_id = p.id and h.kind = 'medication') < 2
        """,
    )

    assert scalar(engine, "select count(*) from patients") == 120
    assert missing == 0


def test_history_has_all_sources_and_bookings_stay_inside_the_clinic(engine):
    assert scalar(engine, "select count(distinct source) from history_entries") == 3
    foreign = scalar(
        engine,
        """
        select count(*) from appointments a
        join slots s on s.id = a.slot_id
        join doctors d on d.id = s.doctor_id
        join patients p on p.id = a.patient_id
        where p.clinic_id <> d.clinic_id
        """,
    )
    assert foreign == 0


def test_nobody_is_booked_with_two_doctors_at_once(engine):
    clashes = scalar(
        engine,
        """
        select count(*) from (
            select a.patient_id, s.starts_at from appointments a
            join slots s on s.id = a.slot_id
            group by a.patient_id, s.starts_at having count(*) > 1
        ) as doubled
        """,
    )

    assert scalar(engine, "select count(*) from appointments") > 0
    assert clashes == 0


def test_clinic_names_are_invented_and_phones_have_the_registered_form(engine):
    from app.api.profile import normalise_phone

    with engine.connect() as connection:
        names = connection.execute(text("select name from clinics")).scalars().all()
        phones = connection.execute(text("select phone from patients")).scalars().all()

    assert names and all(name.startswith("Учебная") for name in names)
    assert all(normalise_phone(phone) == phone for phone in phones)


def test_a_filled_database_is_not_overwritten(engine):
    with Session(engine) as session, pytest.raises(RuntimeError, match="not empty"):
        generate_synthetic.build(
            session,
            seed=1,
            patients=1,
            start=generate_synthetic.DEFAULT_START,
            password_hash="x",
        )
