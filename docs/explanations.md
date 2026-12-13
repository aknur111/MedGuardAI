# Explanations of alerts (MED-33)

FR-32: a natural-language explanation is generated from the rule result and the
retrieved label passage; the model can only explain, it cannot add, remove or change an
alert; without a supporting passage the plain rule text is shown. NFR-03: the model never
creates or removes an alert.

## Setting: generated explanations are off by default

FR-32 is not met yet: in the team review 17 of 88 shown sentences were unsupported
(19.3 %, target 5 %; see Results). The team agreed to merge with this documented as a
limitation and to show only the rule text by default.

- `GENERATED_EXPLANATIONS=false` (default): `POST /alerts/{alert_id}/explanation`
  returns the rule text (mechanism and recommendation) with `mode: "fallback"`,
  `stored: false` and the reason "Generated explanations are turned off". The model is
  not called, nothing is stored, and `GET /prescriptions/{id}` does not show stored
  explanations (`explanation` and `explanation_mode` are `null`). The call is audited.
- `GENERATED_EXPLANATIONS=true`: the flow below. Use it for evaluation, not for doctors,
  until a new run on a new seed with a team review meets the 5 % target.

Set it in `.env` (`docker-compose.yml` passes it to the API).

## Flow

1. The engine raises the alert as before. Nothing in this task touches it.
2. The doctor opens the alert; the screen calls `POST /alerts/{alert_id}/explanation`
   (any doctor who can open the patient). A stored explanation is returned at once.
3. Otherwise `app/api/explanations.py` builds a query from the alert (substances and
   mechanism), embeds it with bge-m3 and takes the nearest label passages of the two
   substances from `label_chunks` (pgvector, MED-29).
4. `app/explanation.py` keeps up to three passages that are close enough (cosine distance
   at most 0.55) and, for an interaction, come from the drug interaction, boxed warning
   or contraindication sections and name the other substance or its group (for example
   a warfarin passage must mention ibuprofen, NSAIDs or anti-inflammatory drugs). This
   is the evidence. Without evidence the model is not asked at all.
5. The model (qwen3.5:4b) writes one to three Russian sentences. For each it gives the
   number of the passage it rests on (0 is the rule text) and copies the words of that
   passage (`quote`).
6. Each sentence is checked without the model and dropped if:
   - the quote is not in the cited passage, or is shorter than 20 characters;
   - for an interaction, the quote itself does not name the other substance or its
     group (a warfarin statement in an ibuprofen label does not explain ibuprofen with
     apixaban);
   - it cites the rule text when that only gives the DDInter rating (then the rule
     text is not offered to the model at all);
   - it names a medicine that is neither in the alert nor in the rule text;
   - it contains a number that is not in the sources;
   - it says the combination is safe;
   - it tells to avoid the combination (or calls it contraindicated) while its quote
     gives no such instruction ("avoid", "contraindicated", "do not", "should not", ...);
     a pointer such as "Refer to the Contraindications section" is not one;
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
- each kind of unsupported sentence is dropped, including the two sentences of alert 98
  from run 3 (a pointer to the contraindications read as "avoid the combination"), while
  a quote that does say "avoid", "contraindicated" or "should not be given" is accepted;
- the alert rows are byte-for-byte the same before and after an explanation, and the
  alerts of a prescription are the same with and without a model (NFR-03);
- access: a doctor of another clinic gets 403.
- the setting: by default the rule text is returned, the model is not asked and nothing
  is stored; an explanation stored while generation was on is not shown after it is
  turned off, neither by the endpoint nor in `GET /prescriptions/{id}`.

## Evaluation

`python -m ai.eval.explanations --judge qwen3:14b` takes 100 interaction alerts of our 27
substances (every DDInter major and minor pair, a seeded sample of moderate ones),
fetches the openFDA labels, retrieves passages as the API does (in memory instead of
pgvector) and runs the explanation. Every sentence that would be shown is judged against
its passage by a larger model; `docs/eval/explanations-review.md` lists them all for a
manual check by a team member.

## Results

Third run, 6 December 2026, 100 interaction alerts, 643 label passages of 27 substances
(`docs/eval/explanations.md`, with the two earlier runs):

- 41 alerts got a generated explanation (90 sentences shown, median 5.9 s);
- 59 showed the rule text: 43 because no interaction passage names the other
  substance, 16 because no sentence survived the checks;
- the checks dropped 58 sentences, 47 of them because the quote did not speak about the
  other medicine;
- the judge model found 5 of 90 shown sentences unsupported (5.6 %), a first manual
  check 2 (2.2 %). They disagree on different sentences (see the evaluation page), so
  FR-32's 5 % is decided by the team review in `docs/eval/explanations-review.md`.

After run 3 a check was added for sentences that tell to avoid the combination
(step 6). Applied to the 90 sentences of run 3 it drops exactly the two of alert 98 and
none of the other 88; alert 98 then shows the rule text. The checks are deterministic and
the prompt is unchanged, so this is a recount of the same answers, not a new run:
88 sentences shown, 5 judged unsupported (5.7 %), 0 by the first manual check (alert 94
still to be checked against the full passage).

**Team review (12 December 2026): 17 of the 88 shown sentences unsupported and one
undecided (19.3 % to 20.5 %), so FR-32 is not met yet.** They add a qualifier the quote does not have
("serious", "in clinical trials"), state a possible or reported effect as certain,
generalise from one pair to a group, or name another drug class.
Until this is fixed and measured again, the team has to decide whether the demo shows
the generated explanations; details on the evaluation page.

Known issues:

- two sentences mix Russian and Latin letters in a name;
- more than half of the alerts get only the rule text: the labels of many of our pairs
  do not mention the other substance in their interaction sections.
