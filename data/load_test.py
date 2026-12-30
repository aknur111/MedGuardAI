"""Response times under load on synthetic data (MED-55, NFR-01, NFR-02).

20 doctors work at the same time, each with a pause of one second between requests:
first they check prescriptions for patients who take 15 medicines, then they search the
patient list. The script prints p50, p95 and the slowest answer, and ends with an error
when p95 is above its limit or a request fails.

It changes the database: patients get medicines and prescriptions. Use a separate one,
filled with synthetic data only, and start the API on it:

    createdb medguard_load     # then set DATABASE_URL to it and run, from the root:
    (cd backend && .venv/bin/alembic upgrade head)
    backend/.venv/bin/python data/generate_synthetic.py --seed 42 --patients 10000
    backend/.venv/bin/python data/load_curated_knowledge.py
    backend/.venv/bin/python data/load_test.py --yes-change-this-database
"""

import argparse
import asyncio
import math
import os
import random
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.models import Doctor, Drug, HistoryEntry, Patient, User  # noqa: E402

MEDICINES = 15
PATIENTS_PER_DOCTOR = 2
LIMITS = {"check": 3.0, "search": 1.0}  # seconds, p95
SEARCHES = ["ива", "се", "ал", "ахм", "ов"]


def percentile(times: list[float], share: float) -> float:
    """The smallest time that at least `share` of the answers did not exceed."""
    ordered = sorted(times)
    return ordered[math.ceil(share * len(ordered)) - 1]


def prepare(url: str) -> tuple[dict[str, list[int]], list[int], int]:
    """Two patients of every doctor's clinic with 15 active medicines each."""
    with Session(create_engine(url)) as session:
        drugs = list(session.scalars(select(Drug.id).order_by(Drug.id)))
        doctors = session.execute(
            select(User.login, Doctor.clinic_id).join(Doctor, Doctor.user_id == User.id)
        ).all()
        chosen: dict[str, list[int]] = {}
        used: set[int] = set()
        for login, clinic_id in doctors:
            ids = session.scalars(
                select(Patient.id)
                .where(Patient.clinic_id == clinic_id, Patient.id.not_in(used))
                .order_by(Patient.id)
                .limit(PATIENTS_PER_DOCTOR)
            ).all()
            used.update(ids)
            chosen[login] = list(ids)
            for patient_id in ids:
                taken = set(
                    session.scalars(
                        select(HistoryEntry.drug_id).where(
                            HistoryEntry.patient_id == patient_id,
                            HistoryEntry.kind == "medication",
                            HistoryEntry.status == "active",
                            HistoryEntry.drug_id.is_not(None),
                        )
                    )
                )
                missing = [d for d in drugs if d not in taken]
                for drug_id in missing[: max(0, MEDICINES - len(taken))]:
                    session.add(
                        HistoryEntry(
                            patient_id=patient_id,
                            kind="medication",
                            drug_id=drug_id,
                            title="load test",
                            source="patient_reported",
                            status="active",
                        )
                    )
        session.commit()
        patients = len(session.scalars(select(Patient.id)).all())
    return chosen, drugs, patients


async def run(args, chosen, drugs) -> dict[str, tuple[list[float], int]]:
    rng = random.Random(1)
    password = os.environ["SEED_PASSWORD"]
    limits = httpx.Limits(max_connections=args.users * 2)
    async with httpx.AsyncClient(base_url=args.api, timeout=60, limits=limits) as client:
        doctors = []
        for login in chosen:
            answer = await client.post("/auth/login", json={"login": login, "password": password})
            answer.raise_for_status()
            token = answer.json()["access_token"]
            doctors.append((login, {"Authorization": f"Bearer {token}"}))

        def check(login, headers):
            body = {"drug_id": rng.choice(drugs), "dose_mg": 10}
            body |= {"times_per_day": 1, "duration_days": 5}
            path = f"/patients/{rng.choice(chosen[login])}/prescriptions"
            return client.post(path, headers=headers, json=body)

        def search(login, headers):
            return client.get("/patients", headers=headers, params={"q": rng.choice(SEARCHES)})

        async def user(number, request, seconds, times, failures):
            login, headers = doctors[number % len(doctors)]
            await asyncio.sleep(rng.random())  # they do not all start in the same moment
            end = time.perf_counter() + seconds
            while time.perf_counter() < end:
                started = time.perf_counter()
                try:
                    answer = await request(login, headers)
                    ok = answer.is_success
                except httpx.HTTPError:
                    ok = False
                if ok:
                    times.append(time.perf_counter() - started)
                else:
                    failures.append(1)
                await asyncio.sleep(1)

        results = {}
        for name, request in (("check", check), ("search", search)):
            if name == "search" and args.no_search:
                continue
            await asyncio.gather(*(user(k, request, 3, [], []) for k in range(3)))  # warm-up
            times, failures = [], []
            await asyncio.gather(
                *(user(k, request, args.seconds, times, failures) for k in range(args.users))
            )
            results[name] = (times, len(failures))
        return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--seconds", type=int, default=30, help="length of each part")
    parser.add_argument("--no-search", action="store_true", help="only the safety check")
    parser.add_argument("--yes-change-this-database", action="store_true", dest="agreed")
    args = parser.parse_args()
    if not args.agreed:
        parser.error("the test adds medicines and prescriptions; see the text in this file")

    chosen, drugs, patients = prepare(os.environ["DATABASE_URL"])
    results = asyncio.run(run(args, chosen, drugs))
    print(f"{args.users} users, {patients} patients, {MEDICINES} medicines per patient")
    passed = True
    for name, (times, failed) in results.items():
        if not times:
            print(f"{name}: every request failed ({failed})")
            passed = False
            continue
        p95 = percentile(times, 0.95)
        good = p95 <= LIMITS[name] and not failed
        passed = passed and good
        print(
            f"{name}: {len(times)} answers, {failed} failed, p50 {percentile(times, 0.5):.2f} s, "
            f"p95 {p95:.2f} s, slowest {max(times):.2f} s, limit {LIMITS[name]:.0f} s: "
            f"{'met' if good else 'NOT MET'}"
        )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
