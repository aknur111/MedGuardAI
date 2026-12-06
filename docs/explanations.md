# Explanations of alerts (MED-33)

FR-32: a natural-language explanation is generated from the rule result and the
retrieved label passage; the model can only explain, it cannot add, remove or change an
alert; without a supporting passage the plain rule text is shown. NFR-03: the model never
creates or removes an alert.

## Flow

1. The engine raises the alert as before. Nothing in this task touches it.
2. The doctor opens the alert; the screen calls `POST /alerts/{alert_id}/explanation`
   (any doctor who can open the patient). A stored explanation is returned at once.
3. Otherwise `app/api/explanations.py` builds a query from the alert (substances and
   mechanism), embeds it with bge-m3 and takes the nearest label passages of the two
   substances from `label_chunks` (pgvector, MED-29).
4. `app/explanation.py` keeps only passages that are close enough (cosine distance at most
   0.55) and, for an interaction, name the other substance or its group (for example a
   warfarin passage must mention ibuprofen, NSAIDs or anti-inflammatory drugs). This is
   the evidence. Without evidence the model is not asked at all.
5. The model (qwen3.5:4b) writes one to three Russian sentences. For each it gives the
   number of the passage it rests on (0 is the rule text) and copies the words of that
   passage (`quote`).
6. Each sentence is checked without the model and dropped if:
   - the quote is not in the cited passage, or is shorter than 20 characters;
   - it names a medicine that is neither in the alert nor in the sources;
   - it contains a number that is not in the sources;
   - it says the combination is safe;
   - it is far in meaning from its quote (bge-m3 cosine similarity below 0.45).
7. If at least one sentence citing a label passage survives, the checked sentences are
   shown with links to the cited passages (DailyMed). Otherwise the doctor sees the rule
   text (mechanism and recommendation), with the reason stored.
8. The result is stored in `alert_explanations` (migration 0011), with every sentence the
   model wrote and why any was dropped, and audited as `explain_alert`. When the model is
   not running the rule text is returned but not stored, so a later call can try again.

`GET /prescriptions/{id}` shows the stored text next to each alert (`explanation`,
`explanation_mode`).

## Tests

`backend/tests/test_explanation.py` uses fake models:

- every "no evidence" case gives the rule text: no passages, passages too far, passages
  that do not name the other medicine, model down, invalid answer twice, only the rule
  cited, nothing supported (7 cases, all fall back);
- each kind of unsupported sentence is dropped;
- the alert rows are byte-for-byte the same before and after an explanation, and the
  alerts of a prescription are the same with and without a model (NFR-03);
- access: a doctor of another clinic gets 403.

## Evaluation

`python -m ai.eval.explanations --judge qwen3:14b` takes 100 interaction alerts of our 27
substances (every DDInter major and minor pair, a seeded sample of moderate ones),
fetches the openFDA labels, retrieves passages as the API does (in memory instead of
pgvector) and runs the explanation. Every sentence that would be shown is judged against
its passage by a larger model; `docs/eval/explanations-review.md` lists them all for a
manual check by a team member.

## Results (6 December 2026, Colab T4)

100 interaction alerts, 643 label passages of 27 substances
(`docs/eval/explanations.md`):

- 29 alerts got a generated explanation (78 sentences shown, median 5.1 s);
- 71 showed the rule text: 46 because no label passage names the other substance,
  25 because the model only cited the rule text (fragment 0);
- the checks dropped 2 sentences whose quote was not in the passage;
- the judge model found 3 of 78 shown sentences unsupported (3.8 %); a first manual
  check finds 5 (6.4 %), with 4 more to check against the full passage. **FR-32's 5 %
  is therefore not yet shown**; the team review in `docs/eval/explanations-review.md`
  decides.

What fails and what to try next:

- a passage can name both substances without being about their combination (99:
  azithromycin compared with amoxicillin). The check cannot see this; restricting
  interaction evidence to the `drug_interactions` and boxed-warning sections, or a
  sentence-level judge at run time, would;
- a statement about one medicine is carried over to its group (27: warfarin to
  rivaroxaban). The prompt should forbid it;
- 25 explanations fell back only because the model leaned on the rule text: the prompt
  should ask for at least one sentence from a label passage;
- two sentences mix Russian and English names.

Any change should be measured on a new sample (another `--seed`), not on this one.
