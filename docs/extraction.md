# Extraction of entities from visit notes (MED-34)

FR-17 asks the system to extract conditions, allergies, medicines and observations from
a free-text visit note into a fixed JSON schema; FR-18 asks the doctor to confirm, edit or
reject each of them before anything reaches the patient history. This page describes how
MED-34 does that and how it is evaluated.

## Flow

1. The doctor writes the note of a visit (`visits.note`).
2. `POST /visits/{visit_id}/extract` (doctor of that visit only) sends the note to the
   local model (`LLM_MODEL`, default `qwen3.5:4b`, see `docs/llm/MED-28-local-model.md`).
3. `app/extraction.py` checks the answer:
   - it must validate against the schema; an invalid answer is retried once, then
     replaced by an empty list with the reason, never passed on;
   - an entity whose words do not occur in the note is dropped (hallucination guard);
   - negated mentions ("аллергии отрицает", "больше не принимает") are returned apart
     and never become suggestions.
4. Each remaining entity is stored as an `entity_suggestions` row with the visit version
   and model, and mapped where possible: medicines and single-drug allergies to
   `drug_id` through `drug_names`, group allergies ("на пенициллины") to the class
   representative, conditions to an ICD-10 code. Unmapped entities stay suggestions
   with no id; Russian names that are not in `drug_names` yet are MED-31.
5. The doctor sends decisions through the existing `POST /visits/{visit_id}/entities`,
   now with `suggestion_id`; the suggestion records `confirm`, `edit` or `reject` and
   the history entry it produced. A suggestion made for an earlier version of the note
   is refused with 409 once the doctor has edited the note; extracting again gives
   suggestions for the current text.

If the model is not running, the endpoint answers `available: false` with the reason and
the doctor enters the entities by hand, as before. The model never decides alerts
(NFR-03): only confirmed entities reach the Drug Safety Engine.

Every call is audited as `extract_entities`.

### When the model is busy

The model reads a note in 11 to 14 s on a laptop (`docs/llm/latency-report-m4.md`), so its work must not hold what other requests need:

- the database connection is given back before the model is called, and taken again to store the suggestions;
- one note is read at a time and two more may wait, for at most 30 s (`LLM_RUNNING`, `LLM_WAITING`, `LLM_WAIT_SECONDS`, for each server process). The next note gets `available: false` at once with the reason "busy", and the doctor enters the findings by hand, as when the model is switched off.

p95 of the safety check while 5 doctors work and N notes are sent to the model together. Load test of 29 December 2026: 2 CPU cores with the API, the database and the load generator on one machine, 10,000 synthetic patients, 215 rules, a stand-in model that answers in 14.2 s.

| Notes at once | Before | After |
|---|---|---|
| 0 | 183 ms | 200 ms |
| 15 | 13,581 ms | 156 ms |
| 20 | 13,592 ms | 144 ms |
| 45 | 41,755 ms, some notes ended with an error 500 | 162 ms, no errors |

Before, the 15 connections of the pool were all held by waiting notes. The target is 3 s (NFR-01).

## Evaluation

There are no real annotated notes we may use, so `ai/eval/notes.py` generates Russian
visit notes from a fixed seed, with the gold entities recorded as they are written
(brand or generic names, Russian endings, doses, frequencies, abbreviations such as
"СД 2 типа", negated allergies and stopped medicines). 100 notes: the first 20 are the
dev set used while writing the prompt, the other 80 the held-out test set.

```bash
ollama pull qwen3.5:4b
python -m ai.eval.extraction --split test --machine "describe the hardware"
```

The command writes `docs/eval/extraction-report.md` and the raw predictions as JSON.
A prediction is correct when it has the right kind and names the gold entity (all its
words, any ending, at most a few extra words such as the dose); each gold entity is
matched once; suggesting a negated mention is a false positive.

## Results

Held-out test set, 80 notes, qwen3.5:4b on a Colab T4: the **first run**, made before any
test error had been seen (`docs/eval/extraction-report.md`; dev set in
`docs/eval/extraction-dev.md`).

| Kind | Precision | Recall | F1 |
|---|---|---|---|
| medication | 0.99 | 0.99 | 0.99 |
| allergy | 1.00 | 0.88 | 0.94 |
| condition | 0.70 | 0.97 | 0.81 |
| observation | 0.98 | 0.99 | 0.98 |

All answers validated against the schema; latency per note median 5.4 s, p95 7.3 s.
FR-17 (F1 >= 0.80 for medicines and allergies) is met on these held-out figures.

The first prompt suggested complaints ("головная боль", "изжога") as conditions (48 of
49 condition false positives), missed the short allergy form "На спиронолактон одышка"
and the abbreviation "БА". Three rules were added to the prompt: complaints are not
conditions, abbreviations of diagnoses are conditions, "На <лекарство> <реакция>" is an
allergy. The example of the last rule is a phrase of test note N027, and the test errors
had been seen, so the test set is no longer held-out for the current prompt. Its second
run (F1 0.98 medication, 1.00 allergy, 0.99 condition, 0.95 observation;
`docs/eval/extraction-test-rerun.md`) only shows that the rules work on the notes they
were written from. The held-out figure for the current
prompt comes from 80 new test notes of seed 2031, run once on the demo laptop (Apple M4,
16 GB) on 12 December 2026 (`docs/eval/extraction-seed2031.md`):

| Kind | Precision | Recall | F1 |
|---|---|---|---|
| medication | 1.00 | 0.94 | 0.97 |
| allergy | 1.00 | 1.00 | 1.00 |
| condition | 0.97 | 0.98 | 0.97 |
| observation | 1.00 | 0.88 | 0.93 |

All answers validated; latency per note median 9.1 s, p95 13.8 s. FR-17 is met. The new rules
hold on unseen notes (condition precision 0.70 to 0.97, all allergies found), but medicine
recall fell from 0.99 to 0.94: ten medicines were missed once each (among them Диротон,
Верошпирон, Омез, Метформин). This is the next thing to fix in the prompt.

What remains: blood pressure and pulse are now missed 10 times (observation recall
0.92), and five medicines were missed once each. Both stay suggestions the doctor can
add by hand.

The first test run also had one note time out (120 s) while the model was loading; the
command now makes one unscored call first, and a note without an answer is reported
apart from an invalid answer.

Limits of this evaluation: the notes are synthetic and more regular than real ones, so
the figures are an upper bound until the pilot clinic's notes can be annotated (MED-21).

## Entities typed by the doctor and ICD-10 aliases

An entity that the doctor adds or edits by hand on `POST /visits/{id}/entities` gets its
substance or ICD-10 code from its name in the same way as a suggestion (`app/mapping.py`),
unless the doctor chose one. Before, a medicine typed by hand stayed "not recognised" and a
diagnosis such as "Острый тонзиллит" had no code, so every check reported insufficient data
(found by Nuray when testing the MED-35 screen).

The ICD-10 table (`app/icd10.py`) now also has common outpatient diagnoses (acute
tonsillitis, pharyngitis, bronchitis, sinusitis, upper respiratory infection, pneumonia,
otitis, cystitis, GERD, migraine and others) and a list of aliases that doctors write:
"ОРВИ", "ангина", "АГ", "ИБС", "СД 2", "Хр. гастрит", "ГЭРБ". An alias matches only as a
whole word, so "аг" is not found in "диагноз", and the longest match wins, so "хронический
тонзиллит" is J35.0, not the acute J03.9.
