"""Fill an empty database with synthetic clinics, doctors, slots and patients (NFR-21).

No real personal data and no external datasets are used. The same seed gives the
same data; only password hashes differ between runs because of their random salt.

    DATABASE_URL=... SEED_PASSWORD=... \\
        backend/.venv/bin/python data/generate_synthetic.py --seed 42 --patients 1000
"""

import argparse
import os
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalog  # noqa: E402
from argon2 import PasswordHasher  # noqa: E402
from sqlalchemy import create_engine, func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import models as m  # noqa: E402

ASTANA = timezone(timedelta(hours=5))
DEFAULT_START = date(2027, 1, 11)  # a Monday; fixed so that runs are reproducible
SLOT_TIMES = [(h, mi) for h in (9, 10, 11, 12, 14, 15, 16) for mi in (0, 30)]
PATIENT_ACCOUNTS = 5


def _full_name(rng: random.Random, sex: str) -> str:
    if sex == "f":
        return f"{rng.choice(catalog.SURNAMES)}а {rng.choice(catalog.FEMALE_NAMES)}"
    return f"{rng.choice(catalog.SURNAMES)} {rng.choice(catalog.MALE_NAMES)}"


def _drugs(session: Session) -> dict[str, m.Drug]:
    drugs = {}
    for ingredient, (drug_class, brands) in catalog.DRUGS.items():
        drug = m.Drug(ingredient=ingredient, drug_class=drug_class)
        session.add(drug)
        session.flush()
        session.add(m.DrugName(drug_id=drug.id, name=ingredient, is_brand=False))
        session.add_all(m.DrugName(drug_id=drug.id, name=b, is_brand=True) for b in brands)
        drugs[ingredient] = drug
    return drugs


def _staff(session: Session, rng: random.Random, password_hash: str):
    session.add(m.User(login="admin", password_hash=password_hash, role=m.Role.ADMINISTRATOR))
    clinics, doctors = [], []
    number = 0
    for name, city in catalog.CLINICS:
        clinic = m.Clinic(name=name, city=city)
        session.add(clinic)
        session.flush()
        clinics.append(clinic)
        for specialty in catalog.SPECIALTIES:
            number += 1
            user = m.User(login=f"doctor{number}", password_hash=password_hash, role=m.Role.DOCTOR)
            session.add(user)
            session.flush()
            doctor = m.Doctor(
                user_id=user.id,
                clinic_id=clinic.id,
                full_name=_full_name(rng, rng.choice("fm")),
                specialty=specialty,
            )
            session.add(doctor)
            session.flush()
            doctors.append(doctor)
    return clinics, doctors


def _history(session, rng, patient, group, doctor, drugs, recorded_at) -> None:
    def add(kind, title, **fields):
        source = rng.choices(list(m.EntrySource), weights=[4, 4, 2])[0]
        confirmed = doctor.id if source is m.EntrySource.DOCTOR_CONFIRMED else None
        session.add(
            m.HistoryEntry(
                patient_id=patient.id,
                kind=kind,
                title=title,
                source=source,
                confirmed_by=confirmed,
                recorded_at=recorded_at,
                **fields,
            )
        )

    available = [c for c, (_, _, groups) in catalog.CONDITIONS.items() if group in groups]
    chronic = rng.sample(available, k=1 if group == "student" else rng.randint(2, 3))
    medicines: list[str] = []
    for code in chronic:
        title, usual, _ = catalog.CONDITIONS[code]
        add(m.EntryKind.CONDITION, title, code=code)
        medicine = rng.choice(usual)
        if medicine not in medicines:
            medicines.append(medicine)

    # Students take 2 to 3 medicines, staff 4 to 6 (physician interview, P1).
    target = rng.randint(2, 3) if group == "student" else rng.randint(4, 6)
    extra = [d for d in catalog.OVER_THE_COUNTER if d not in medicines]
    rng.shuffle(extra)
    while len(medicines) < target and extra:
        medicines.append(extra.pop())
    for medicine in medicines:
        add(
            m.EntryKind.MEDICATION,
            medicine,
            drug_id=drugs[medicine].id,
            details=rng.choice(["1 раз в день", "2 раза в день", "по требованию"]),
        )

    if rng.random() < 0.15:
        allergy, drug = rng.choice(list(catalog.ALLERGIES.items()))
        add(
            m.EntryKind.ALLERGY,
            allergy,
            drug_id=drugs[drug].id,
            details=rng.choice(catalog.REACTIONS),
        )


def _patients(session, rng, count, clinics, doctors, drugs, start, password_hash):
    recorded_at = datetime.combine(start - timedelta(days=30), datetime.min.time(), ASTANA)
    patients = []
    for number in range(1, count + 1):
        group = "student" if rng.random() < 0.6 else "staff"
        age = rng.randint(18, 25) if group == "student" else rng.randint(26, 65)
        sex = rng.choice("fm")
        clinic = rng.choices(clinics, weights=[6, 3, 1])[0]
        user_id = None
        if number <= PATIENT_ACCOUNTS:
            user = m.User(
                login=f"patient{number}", password_hash=password_hash, role=m.Role.PATIENT
            )
            session.add(user)
            session.flush()
            user_id = user.id
        patient = m.Patient(
            user_id=user_id,
            clinic_id=clinic.id,
            full_name=_full_name(rng, sex),
            birth_date=date(start.year - age, rng.randint(1, 12), rng.randint(1, 28)),
            sex=sex,
            phone=f"+7700000{number:04d}",
        )
        session.add(patient)
        session.flush()
        doctor = rng.choice([d for d in doctors if d.clinic_id == clinic.id])
        _history(session, rng, patient, group, doctor, drugs, recorded_at)
        patients.append(patient)
    return patients


def _slots(session, rng, doctors, patients, start) -> None:
    days = [start + timedelta(days=i) for i in range(14)]
    busy: set[tuple[int, datetime]] = set()
    for doctor in doctors:
        own = [p for p in patients if p.clinic_id == doctor.clinic_id]
        for day in (d for d in days if d.weekday() < 5):
            for hour, minute in SLOT_TIMES:
                begins = datetime(day.year, day.month, day.day, hour, minute, tzinfo=ASTANA)
                slot = m.Slot(
                    doctor_id=doctor.id, starts_at=begins, ends_at=begins + timedelta(minutes=30)
                )
                session.add(slot)
                if own and rng.random() < 0.3:
                    patient_id = rng.choice(own).id
                    # Nobody can be with two doctors at once, as in the booking API.
                    if (patient_id, begins) in busy:
                        continue
                    busy.add((patient_id, begins))
                    session.flush()
                    session.add(
                        m.Appointment(
                            slot_id=slot.id,
                            patient_id=patient_id,
                            created_at=begins - timedelta(days=3),
                        )
                    )


def build(session: Session, *, seed: int, patients: int, start: date, password_hash: str) -> None:
    """Add the whole synthetic data set to an empty database. The caller commits."""
    if session.scalar(select(func.count()).select_from(m.Clinic)):
        raise RuntimeError("The database is not empty. Recreate it before generating data.")
    rng = random.Random(seed)
    drugs = _drugs(session)
    clinics, doctors = _staff(session, rng, password_hash)
    people = _patients(session, rng, patients, clinics, doctors, drugs, start, password_hash)
    _slots(session, rng, doctors, people, start)
    session.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--patients", type=int, default=1000)
    parser.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START)
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL")
    password = os.environ.get("SEED_PASSWORD")
    if not url or not password:
        parser.error("DATABASE_URL and SEED_PASSWORD must be set")

    engine = create_engine(url)
    with Session(engine) as session:
        build(
            session,
            seed=args.seed,
            patients=args.patients,
            start=args.start,
            password_hash=PasswordHasher().hash(password),
        )
        session.commit()
    print(f"generated {args.patients} patients with seed {args.seed}")


if __name__ == "__main__":
    main()
