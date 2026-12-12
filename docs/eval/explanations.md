# Alert explanation evaluation (MED-33)

2026-12-06 13:55 UTC: model qwen3.5:4b, embeddings bge-m3, judge qwen3:14b, Colab T4 16 GB; 100 interaction alerts (seed 2028), 643 label passages.

| | Count |
|---|---|
| Alerts with a generated explanation | 41 |
| Alerts shown the rule text (fallback) | 59 |
| Sentences shown to the doctor | 90 |
| ... judged unsupported | 5 of 90 |
| Sentences dropped by the checks | 58 |

Unsupported statements among those shown: **5.6 %** (FR-32 target at most 5 %: **not met**).
Time per generated explanation: median 5.9 s, max 25.2 s.

## Why the rule text was shown

- No label passage supports this alert: 43
- No sentence of the model is supported by a label passage: 16

## Why sentences were dropped

- the quote does not speak about the other medicine: 47 (ibuprofen 8, losartan 4, carbamazepine 4, clarithromycin 4, diclofenac 4, lisinopril 3, warfarin 3, enalapril 3, valsartan 2, apixaban 2, rivaroxaban 2, atorvastatin 1, azithromycin 1, omeprazole 1)
- the quote is not in the cited passage: 7
- cites the general rating, not a passage: 5
- names another medicine: 2
- cites a passage that was not given: 2

## Sentences judged unsupported

- 5 (apixaban + naproxen), sentence 1, cites the rule text: the judge objects that the text does not name apixaban or naproxen.
- 6 (apixaban + rivaroxaban): the rivaroxaban label speaks of "other anticoagulants", not of apixaban.
- 12 (rivaroxaban + naproxen), sentences 1 and 2, cite the rule text: same objection as 5.
- 12 (rivaroxaban + naproxen), sentence 3: the naproxen label speaks of "anticoagulants such as warfarin", not of rivaroxaban.

## Manual check

A first manual check of all 90 sentences (`explanations-review.md`) disagrees with the
judge in both directions:

- the three sentences that cite the rule text are supported: fragment 0 is the engine's
  rule for exactly that pair, but the judge was shown it without saying so. The two that
  read "other anticoagulants" / "anticoagulants" as covering apixaban and rivaroxaban are
  supported too;
- the judge accepted two sentences of alert 98 (omeprazole + clarithromycin) that say the
  label tells to avoid the combination; it only refers to the contraindications of
  clarithromycin and amoxicillin, and the two are given together against H. pylori.

By the manual check 2 of 90 sentences are unsupported (2.2 %), with one more to check
against the full passage (94). The judge (5.6 %) and the manual check (2.2 %) are on
opposite sides of the 5 % target, so the team review decides.

## After run 3: the check for "avoid" sentences

A deterministic check was added after this run: a sentence that tells to avoid the
combination, or calls it contraindicated, is dropped unless its quote gives that
instruction itself. On the 90 sentences above it drops only the two of alert 98 (which
then shows the rule text). Recounted on the same answers (prompt unchanged): 88 sentences
shown; judge 5 of 88 (5.7 %), all five the disagreements explained above; first manual
check 0 of 88, with alert 94 still to be checked.

## Team review

Done on 12 December 2026 in `explanations-review.md` (Altynay Yertay, from the sentence
and its quote, strict faithfulness): **17 of 88 shown sentences unsupported and one (82)
undecided: 19.3 % to 20.5 %. FR-32 (at most 5 %) is not met either way.** The
team review is stricter than the judge and the first check: a sentence is unsupported
when it adds a qualifier the quote does not have ("serious", "in clinical trials"),
states as certain what the source says may happen or was reported (1, 20, 44),
generalises from one pair to a group (4, 40), or names the wrong drug class (69).
52, 56 and 64 were checked against the published ciprofloxacin label: it says
"pre-clinical studies", while the sentences say clinical trials.
Next step: checks for these patterns, then a new run on a new seed with a new team review.

`python -m ai.eval.explanations --rejudge <run>.json` now shows the judge where each
fragment comes from (the rule for this pair, or which label and section); it has not
been run yet because the Colab session ended.

## Earlier runs

| Run | Change | Generated | Shown | Judge unsupported | Manual check |
|---|---|---|---|---|---|
| 1 (seed 2026) | first version | 29 | 78 | 3 (3.8 %) | 5 (6.4 %) |
| 2 (seed 2027) | interaction sections only; prompt: cite a label, no carry-over | 54 | 144 | 8 (5.6 %) | about 13 (9 %) |
| 3 (seed 2028) | quote must name the other medicine; no generic rating as a source; no medicines from label passages | 41 | 90 | 5 (5.6 %) | 2 (2.2 %) |

The major and minor DDInter pairs are in every sample and only the moderate ones are
drawn by the seed, so the three samples overlap; the runs are not independent test sets.
Run 2 showed that more explanations also brought more unsupported ones; the checks of run
3 drop most of them (58 sentences dropped) at the cost of 13 explanations.
