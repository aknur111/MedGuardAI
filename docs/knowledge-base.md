# Knowledge base: DDInter interactions and label passages (MED-29)

Task: [MED-29](https://medguard.youtrack.cloud/issue/MED-29). Requirements: FR-22 to FR-28, FR-32, NFR-04, NFR-10, NFR-20. Code: `backend/app/knowledge.py`, script `data/load_knowledge.py`, migration `0009`.

## What is loaded

| Part | Source | Licence | Table | Versioning |
|---|---|---|---|---|
| Drug-drug interactions | DDInter 2.0, download files by ATC group | CC BY-NC-SA 4.0 | `rules` (`DDI-<id>-<id>`) | `source_version` = download date; rules missing from a newer download are switched off, never deleted |
| Allergy, contraindication, duplication and dose rules | MedGuard curated starter set 0.2 | team | `rules` (`AL-`, `CI-`), `dose_limits` | `source_version` = 0.2; `sync_curated` updates databases seeded with 0.1 |
| Label passages for explanations | openFDA drug labels (newest prescription label of the single substance) | public domain | `label_chunks` with `vector(1024)` | `source_version` = label set id and version, `source_date` = label effective date, `source_url` = DailyMed page |

Levels: DDInter **Major → critical**, **Moderate → review**, **Minor → informational**. Pairs that DDInter lists with level **Unknown** are not loaded by default: they have no rating, and loading them would show unrated alerts for most pairs (alert fatigue, Section 3.3). `--include-unknown` loads them as informational.

One pair gives one active rule, and every rule keeps its own level, text and source:

- When DDInter rates a pair more severely than the curated set, the DDInter rule is used and the curated one is switched off.
- When the curated rule is as severe or more severe, it stays, and the DDInter rule is stored switched off (`ddinter_kept_off` in the load report). A curated "Do not combine" is never shown at a lower DDInter level.
- An Unknown DDInter pair (`--include-unknown`) never replaces a curated rule.
- A DDInter rule always has DDInter's own short text saying what its rating means, never the team's text; the explanation (MED-33) adds the label passage.
- If a pair appears more than once in the download, the most severe rating is used.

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
| Warfarin + NSAID critical, apixaban/rivaroxaban + NSAID review | DDInter rates all of them Major → critical. For apixaban and rivaroxaban the DDInter rule replaces the curated review rule; for warfarin the curated critical rule stays, with its own text |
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

The loader refuses a DDInter file without the DDInter columns or without rows (an empty answer, an HTML error page), and a load that would switch off more than 5 rules and more than 10 % of the active DDInter rules; nothing is changed then. If such a load is right, run it again with `--allow-mass-deactivation`.

Ollama must be running with `bge-m3` pulled for the embeddings; `--no-embed` stores the passages without vectors and a later run fills them in. The script writes a summary to `docs/knowledge-base-load.json`.

Labels are requested newest first (`sort=effective_time:desc`), and the newest label of the single substance for the outpatient route (oral; inhaled or oral for salbutamol) is used, or the newest of any route if there is none. Each run replaces the passages of every substance it looked up: a substance whose label is no longer found, or no longer has any of the sections we use, loses its old passages, so an explanation never quotes an outdated label.

Only this script reaches the internet, and only for public reference data; the application reads its own tables at run time (NFR-08).

## Tests

`backend/tests/test_knowledge.py` (PostgreSQL with pgvector, `TEST_DATABASE_URL`): reading and selecting DDInter rows, refusing empty or broken files and mass switching off, the most severe of duplicate rows, rule versions and switching off, one alert per conflict with each rule's own level, text and source, Unknown pairs never replacing curated rules, the outpatient label route, the review fixes above, curated sync, passage chunking, storing and finding passages by vector, removing passages of a substance without a current label, asking openFDA for the newest labels first, refusing vectors of the wrong size.

## Licence note

DDInter 2.0 is CC BY-NC-SA 4.0: use in the thesis and the non-commercial prototype is allowed with attribution; the downloaded files are not committed to the repository, the script downloads them. The interface and the thesis must name DDInter 2.0 and its licence (NFR-20).
