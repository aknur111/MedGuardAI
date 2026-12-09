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

Held-out test set, 80 notes, qwen3.5:4b on a Colab T4 (full tables and every error in
`docs/eval/extraction-report.md`, dev set in `docs/eval/extraction-dev.md`).

| Kind | F1, first prompt | F1, current prompt |
|---|---|---|
| medication | 0.99 | 0.98 |
| allergy | 0.94 | 1.00 |
| condition | 0.81 | 0.99 |
| observation | 0.98 | 0.95 |

All answers validated against the schema; latency per note median 4.8 s, p95 6.6 s.
FR-17 (F1 >= 0.80 for medicines and allergies) is met.

The first prompt suggested complaints ("головная боль", "изжога") as conditions (48 of
49 condition false positives), missed the short allergy form "На спиронолактон одышка"
and the abbreviation "БА". Three rules were added to the prompt from the errors of the
**dev** set, which showed the same patterns: complaints are not conditions,
abbreviations of diagnoses are conditions, "На <лекарство> <реакция>" is an allergy. The
test set was then run once more. Its errors had been seen after the first run, so the
second test figure is slightly optimistic; the dev and test errors were the same kind.

What remains: blood pressure and pulse are now missed 10 times (observation recall
0.92), and five medicines were missed once each. Both stay suggestions the doctor can
add by hand.

The first test run also had one note time out (120 s) while the model was loading; the
command now makes one unscored call first, and a note without an answer is reported
apart from an invalid answer.

Limits of this evaluation: the notes are synthetic and more regular than real ones, so
the figures are an upper bound until the pilot clinic's notes can be annotated (MED-21).
