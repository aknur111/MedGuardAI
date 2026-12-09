# Knowledge base: DDInter interactions and label passages (MED-29)

Task: [MED-29](https://medguard.youtrack.cloud/issue/MED-29). Requirements: FR-22 to FR-28, FR-32, NFR-04, NFR-10, NFR-20. Code: `backend/app/knowledge.py`, script `data/load_knowledge.py`, migration `0009`.

## What is loaded

| Part | Source | Licence | Table | Versioning |
|---|---|---|---|---|
| Drug-drug interactions | DDInter 2.0, download files by ATC group | CC BY-NC-SA 4.0 | `rules` (`DDI-<id>-<id>`) | `source_version` = download date; rules missing from a newer download are switched off, never deleted |
| Allergy, contraindication, duplication and dose rules | MedGuard curated starter set 0.2 | team | `rules` (`AL-`, `CI-`), `dose_limits` | `source_version` = 0.2; `sync_curated` updates databases seeded with 0.1 |
| Label passages for explanations | openFDA drug labels (newest prescription label of the single substance) | public domain | `label_chunks` with `vector(1024)` | `source_version` = label set id and version, `source_date` = label effective date, `source_url` = DailyMed page |

Levels: DDInter **Major → critical**, **Moderate → review**, **Minor → informational**. Pairs that DDInter lists with level **Unknown** are not loaded by default: they have no rating, and loading them would show unrated alerts for most pairs (alert fatigue, Section 3.3). `--include-unknown` loads them as informational.

When DDInter rates a pair that the curated set also has, the DDInter rule is used and the curated one is switched off, so one conflict gives one alert. The curated mechanism and recommendation text is kept on the DDInter rule where it exists; otherwise a short text says what the DDInter rating means, and the explanation (MED-33) adds the label passage.

## DDInter coverage of our 27 substances

From the files downloaded on 5 December 2026 (checked in Colab before writing the loader):

| DDInter level | Pairs | Loaded as |
|---|---|---|
| Major | 28 | critical |
| Moderate | 89 | review |
| Minor | 8 | informational |
| Unknown | 178 | not loaded |
| **Total** | **303** | **125 rules** |

DDInter names two substances differently; the loader maps acetaminophen → paracetamol and albuterol → salbutamol.

## Changes from the review of #22

| Finding in the review | Now |
|---|---|
| ACE inhibitor + ARB (dual RAAS blockade) had no rule | DDInter rates lisinopril + losartan, lisinopril + valsartan, enalapril + losartan, enalapril + valsartan as Major → critical |
| Warfarin + NSAID critical, apixaban/rivaroxaban + NSAID review | DDInter rates all of them Major → critical; the curated rules for these pairs are switched off |
| Metformin and NSAID with any N18 code were critical | N18 → review (check the filtration rate); new rules for N18.4 and N18.5 → critical. The engine now lets the narrower code win, so a patient with N18.4 gets one critical alert, not a review and a critical one |
| Azithromycin 1 g once flagged as exceeded | Adult limit 1000 mg single and daily |
| `label_chunks.embedding` had no size | `vector(1024)` for bge-m3 (MED-28) with an HNSW cosine index |

Not changed here, because it is engine logic of MED-20 rather than knowledge: re-prescribing the medicine the patient already takes still gives a critical duplication alert.

## Running

```bash
set -a; . ./.env; set +a          # DATABASE_URL, OLLAMA_URL, EMBED_MODEL
(cd backend && .venv/bin/alembic upgrade head)
backend/.venv/bin/python data/generate_synthetic.py --seed 42 --patients 1000   # creates the drugs
backend/.venv/bin/python data/load_curated_knowledge.py                         # first seed of MED-20
backend/.venv/bin/python data/load_knowledge.py                                 # this task
```

Ollama must be running with `bge-m3` pulled for the embeddings; `--no-embed` stores the passages without vectors and a later run fills them in. The script writes a summary to `docs/knowledge-base-load.json`.

Labels are requested newest first (`sort=effective_time:desc`), and the newest label of the single substance is used. Each run replaces the passages of every substance it looked up: a substance whose label is no longer found, or no longer has any of the sections we use, loses its old passages, so an explanation never quotes an outdated label.

Only this script reaches the internet, and only for public reference data; the application reads its own tables at run time (NFR-08).

## Tests

`backend/tests/test_knowledge.py` (PostgreSQL with pgvector, `TEST_DATABASE_URL`): reading and selecting DDInter rows, rule versions and switching off, one alert per conflict, the review fixes above, curated sync, passage chunking, storing and finding passages by vector, removing passages of a substance without a current label, asking openFDA for the newest labels first, refusing vectors of the wrong size.

## Licence note

DDInter 2.0 is CC BY-NC-SA 4.0: use in the thesis and the non-commercial prototype is allowed with attribution; the downloaded files are not committed to the repository, the script downloads them. The interface and the thesis must name DDInter 2.0 and its licence (NFR-20).
