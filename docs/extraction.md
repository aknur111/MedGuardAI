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
   the history entry it produced.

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

## Results (6 December 2026, qwen3.5:4b, Colab T4)

Held-out test set, 80 notes (full table and every error in `docs/eval/extraction-report.md`;
dev set in `docs/eval/extraction-dev.md`):

| Kind | Precision | Recall | F1 |
|---|---|---|---|
| medication | 0.99 | 0.99 | 0.99 |
| allergy | 1.00 | 0.88 | 0.94 |
| condition | 0.70 | 0.97 | 0.81 |
| observation | 0.98 | 0.99 | 0.98 |

All 80 answers validated against the schema; latency per note median 5.4 s, p95 7.3 s.
FR-17 (F1 >= 0.80 for medicines and allergies) is met on this set.

What goes wrong:

- complaints and symptoms ("головная боль", "изжога после еды") are suggested as
  conditions: 48 of the 49 condition false positives. The doctor rejects them in one
  click, but they are noise; the next prompt change should say that complaints are not
  conditions, tuned on the dev set (which shows the same pattern) and then re-tested;
- the short allergy form "На спиронолактон одышка" is missed 5 times out of 41, once
  suggested as a medicine instead;
- the abbreviation "БА" (asthma) is missed or taken for an observation;
- two brand names (Финлепсин, Зиртек) were missed once each.

The first run of the test set had one note time out (120 s) because the model was still
loading; the command now makes one unscored call first, and a note without an answer is
reported apart from an invalid answer. The numbers above are from the second run.

Limits of this evaluation: the notes are synthetic and more regular than real ones, so
the figures are an upper bound until the pilot clinic's notes can be annotated (MED-21).
