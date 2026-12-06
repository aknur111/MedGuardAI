# Alert explanation evaluation (MED-33)

2026-12-06 09:48 UTC: model qwen3.5:4b, embeddings bge-m3, judge qwen3:14b, Colab T4 16 GB; 100 interaction alerts, 643 label passages.

| | Count |
|---|---|
| Alerts with a generated explanation | 29 |
| Alerts shown the rule text (fallback) | 71 |
| Sentences shown to the doctor | 78 |
| ... judged unsupported | 3 of 78 |
| Sentences dropped by the checks | 2 |

Unsupported statements among those shown: **3.8 %** (FR-32 target at most 5 %: **met**).
Time per generated explanation: median 5.1 s, max 11.0 s.

## Why the rule text was shown

- No label passage supports this alert: 46
- No sentence of the model is supported by a label passage: 25

## Why sentences were dropped

- the quote is not in the cited passage: 2

## Sentences judged unsupported

- 9 (apixaban + diclofenac): Сочетание апиксабана и диклофенака повышает риск желудочно-кишечного кровотечения, так как НПВС увеличивают вероятность кровотечений. — The passage says NSAIDs, including diclofenac, may increase the risk of bleeding, but does not mention apixaban or the combination.
- 15 (warfarin + rivaroxaban): Сочетание этих препаратов значительно повышает риск кровотечений, так как ривароксабан увеличивает вероятность кровотечения при одновременном использовании с варфарином. — The passage lists drugs that raise bleeding risk with warfarin; rivaroxaban is not among them.
- 98 (clarithromycin + omeprazole): Сочетание омепразола и кларитромицина требует осторожности из-за риска гиперчувствительности к компонентам препарата. — The passage does not say the combination needs caution because of hypersensitivity; it adds a specific risk.

## Manual check

A first manual check of all 78 sentences (`explanations-review.md`) agrees with the three
above and finds two more the judge accepted:

- 99 (amoxicillin + azithromycin): the passage compares azithromycin with amoxicillin, it
  does not say that taking them together raises the risk of cardiovascular death;
- 27 (rivaroxaban + ibuprofen): a statement about warfarin is carried over to all
  anticoagulants.

That makes 5 of 78 (6.4 %), above the 5 % target, with four more sentences to check
against the full passage. The judge result alone is not enough evidence for FR-32; the
team review in `explanations-review.md` decides.
