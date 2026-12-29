# Usability test with the System Usability Scale (MED-51)

Requirement NFR-12: a SUS score of at least 70 in a test with at least 5 participants, and the main doctor flow (open patient, record, check, decide) takes at most 6 clicks from the patient list.

| File | What it is |
|---|---|
| `README.md` | This protocol |
| `consent-ru.md` | Consent form, read and signed before the session (paper copies stay with the team) |
| `moderator-script-ru.md` | What the moderator says, the task cards and the observation sheet |
| `sus-questionnaire-ru.md` | The SUS questionnaire in Russian, filled in right after the tasks |
| `responses-template.csv` | One row per participant: SUS answers and task results, anonymous |
| `sus_score.py` | Computes SUS per participant, mean, SD and 95 % CI, and the task summary |
| `results.md` | The results for the thesis: click count (measured), SUS (after the sessions) |

## Participants

- At least **5** people who can play the doctor: practising physicians, residents or senior medical students. NFR-12 concerns the doctor's flow, so the score counts only these participants.
- Optionally, 3 or more people for the patient's flow (registration, history, booking). Their SUS is reported apart.
- No one from the team, and no one who has seen the application before.
- Each participant gets an ID (`D1`, `D2`, … for doctors, `P1`, … for patients). Only the ID, the role group (physician / resident / student) and years of experience as a range are recorded. Names stay on the paper consent forms, which are not stored in the repository.

## Setup

- One laptop with the application in demo mode (`NEXT_PUBLIC_USE_MOCKS=true`), Russian interface, 1440 × 900 or larger, a mouse.
- Before each session:
  - reload the page;
  - sign out;
  - clear the browser storage (DevTools → Application → Clear site data), so that every participant starts from the same demo data.
- The moderator reads the script and does not help with the tasks. A second team member writes the observation sheet: time per task, success, errors, where the participant hesitated. No audio or video is recorded.
- A session takes about 25–30 minutes.

## Procedure

1. Consent (`consent-ru.md`), 2 minutes.
2. Introduction from the script, 2 minutes: the application is being tested, not the participant; think aloud.
3. The tasks (`moderator-script-ru.md`), about 15 minutes. One task card at a time. A task ends when the participant says they are done, or gives up, or after 5 minutes.
4. SUS (`sus-questionnaire-ru.md`), 3 minutes, on paper or in a form, without the moderator looking.
5. Three short questions from the script, 5 minutes.

## Measures

| Measure | How |
|---|---|
| SUS score per participant, mean, SD, 95 % CI | `sus_score.py` (standard scoring: odd items score − 1, even items 5 − score, sum × 2.5) |
| Task success | 1 done without help, 0.5 done with a hint, 0 not done |
| Time per task | stopwatch, from reading the card to "done" |
| Errors and hesitations | the observation sheet, in free text without personal data |
| Clicks of the main doctor flow | measured automatically by `frontend/e2e/click-count.spec.ts` (see `results.md`) |

The target is reached when the mean SUS of the doctor participants is **≥ 70** and there are **≥ 5** of them. With only 5 participants the confidence interval is wide, so `results.md` reports it next to the mean.

## Running the analysis

```bash
python3 docs/usability/sus_score.py docs/usability/responses.csv
python3 docs/usability/sus_score.py --self-test   # checks the scoring on known answers
```

Copy `responses-template.csv` to `responses.csv` and fill in one row per participant.

## Anonymity

The repository holds only participant IDs, the role group, an experience range, answers, times and notes without names. Do not write down names, places of work or anything a participant says about real patients. Consent forms stay on paper with the team, as for the interview in `docs/interviews/`.
