# Synthetic data

`generate_synthetic.py` fills an empty MedGuard database with invented clinics,
doctors, free and booked slots, and patients with their medical history. There is
no real personal data and no external dataset.

## Run

Start the database, apply the migrations, then run from the repository root:

```bash
set -a; . ./.env; set +a
backend/.venv/bin/python data/generate_synthetic.py --seed 42 --patients 1000
```

`SEED_PASSWORD` in `.env` becomes the password of every generated account.

| Option | Default | Meaning |
|---|---|---|
| `--seed` | 42 | Seed of the random generator |
| `--patients` | 1000 | Number of patients |
| `--start` | 2027-01-11 | First day of the two weeks with doctor slots |

The generator stops if the database already has data. To start again:

```bash
(cd backend && .venv/bin/alembic downgrade base && .venv/bin/alembic upgrade head)
```

## Reproducibility

The same seed, patient count and start date give the same rows with the same
identifiers in a freshly migrated database. Only password hashes differ, because
every hash has a random salt. `backend/tests/test_generator.py` checks this.

## What is generated

- 3 clinics with 4 doctors each: therapist, cardiologist, endocrinologist, neurologist.
- 30 minute slots on weekdays for two weeks; about 30% of them are booked by
  patients of the same clinic.
- About 60% students (18 to 25 years, one chronic condition, 2 to 3 medicines) and
  40% staff (26 to 65 years, 2 to 3 chronic conditions, 4 to 6 medicines). The
  medicine counts follow the physician interview.
- Every patient has at least one chronic condition with an ICD-10 code and at least
  two current medicines. About 15% have a drug allergy.
- Every history entry is marked as patient reported, doctor confirmed or visit record.
  The label only says where an entry would have come from; no visit rows are generated.
- A few patients have a recorded allergy to a medicine they already take. They are left
  in as cases for the safety check. No patient has two bookings at the same time.
- Clinic names are invented.
- Accounts: `admin`, `doctor1` to `doctor12`, `patient1` to `patient5`. Other
  patients have no account yet.

The distributions are chosen for testing the safety checks. They do not describe
the real population of any clinic.

## Knowledge base (MED-29)

`load_knowledge.py` brings the curated rules up to date, loads the rated DDInter 2.0
interactions between our substances and the openFDA label passages with bge-m3 vectors.
Run it after the generator and `load_curated_knowledge.py`, with Ollama running:

```bash
backend/.venv/bin/python data/load_knowledge.py
```

Sources, licences, level mapping and coverage: [docs/knowledge-base.md](../docs/knowledge-base.md).
