# Usability test results (MED-51, NFR-12)

Status: the click count is measured; the SUS sessions have not been run yet.

## 1. Clicks of the main doctor flow

NFR-12: open patient, record, check, decide, in at most 6 clicks from the patient list.

Measured automatically by `frontend/e2e/click-count.spec.ts` on the demo data. The test counts real clicks in the browser from the patient list to the decision. Typing is not counted. Clicks into text fields are counted separately.

| Case | Button and link clicks | Clicks into text fields | NFR-12 (≤ 6) |
|---|---|---|---|
| Safe medicine (Сумамед): no decision needed | **9** | 3 | not met |
| Medicine with an allergy (Флемоксин): the doctor accepts the risk | **11** | 4 | not met |

The clicks, in order:

| # | Safe medicine | Step |
|---|---|---|
| 1 | Patient row in the list | open patient |
| 2 | «Начать приём» | open patient |
| 3 | «Разобрать запись» | record |
| 4 | «Подтвердить все» | record |
| 5 | «Подтвердить и проверить» | record |
| 6 | «Проверить назначение» | check |
| 7 | «Найти препарат» | check |
| 8 | The medicine in the search results | check |
| 9 | «Проверить» | check |
| 10–11 | «Принять риск…», «Принять риск» (only when a risk is accepted) | decide |

The flow is not "one screen" because the record and the check are separate steps by design: FR-18 says nothing reaches the history unconfirmed, and FR-27 makes the doctor decide on every critical alert.

### Ways to reach 6 (for the team to decide)

| Change | Saves |
|---|---|
| «Начать приём» right in the patient row, without opening the card first | 1 |
| «Подтвердить и проверить» opens the check screen directly, without the «Проверить назначение» step | 1 |
| The medicine search is open on the check screen, without «Найти препарат» | 1 |

With all three the safe case takes 6 clicks, and accepting a risk takes 8. Accepting a risk always needs the decision and its confirmation, two clicks that are there on purpose (FR-27). The test keeps the current numbers as limits, so the flow cannot grow unnoticed; lower them after such a change.

## 2. SUS and tasks

To be filled after the sessions (protocol in `README.md`):

```bash
python3 docs/usability/sus_score.py docs/usability/responses.csv --markdown
```

Paste the output here:

- participants (IDs, group, experience range);
- SUS per participant;
- mean, SD, 95 % CI, and whether the target is met (≥ 5 participants, mean ≥ 70);
- task success and median time.

Then add:

- **Main problems seen**: from the observation sheets, grouped, how many participants met each;
- **What participants said**: short paraphrases without names;
- **Changes made or proposed**: with links to YouTrack tasks.

Date of the sessions, the build tested (commit) and the moderator: ____
