# End-to-end tests (MED-38, MED-48)

`doctor-flow.spec.ts` drives the app in Chromium as a doctor would (NFR-17):

1. sign in as a doctor;
2. find a patient with a penicillin allergy in the patient list and start the visit;
3. write the visit and let MedGuard read it;
4. remove one finding, change the dose of another, confirm the rest (saving stays disabled until every finding is decided);
5. check amoxicillin (goes to «Нельзя» because of the allergy) and azithromycin (does not);
6. accept the amoxicillin risk, which needs a comment;
7. make the intake schedule, try a time that breaks the minimum interval (refused), move it within the rules and approve the schedule.

`patient-flow.spec.ts` (MED-48): a new patient registers (checking the 3-minute limit of FR-04), adds history entries and sees their label and date, withdraws one, books a free time, cancels it, and sees only an approved schedule under «Лекарства».

`admin-flow.spec.ts` (MED-49): the administrator sees the counts per clinic, switches a doctor's access off (with the API, that doctor's sign-in is then refused) and back on, finds both switches in the event journal without the doctor's name, filters the login journal by failures and checks a wrong date range, and exports the CSV with the same columns and rows as the table.

## Run

```bash
cd frontend
npx playwright install chromium      # once
npm run test:e2e                      # demo data, no backend
```

Against the real backend: start PostgreSQL, apply the migrations, load the synthetic data with the default seed and 200 patients, start the model stand-in and the API, then run the test in API mode:

```bash
backend/.venv/bin/python data/generate_synthetic.py --seed 42 --patients 200
backend/.venv/bin/python data/load_curated_knowledge.py
python3 frontend/e2e/fake_ollama.py &                      # instead of Ollama
(cd backend && .venv/bin/uvicorn app.main:create_app --factory --port 8000 &)
cd frontend && E2E_MODE=api E2E_PASSWORD="$SEED_PASSWORD" npm run test:e2e
```

`fake_ollama.py` answers the extraction prompt in its JSON schema by finding a few known words. It replaces the local model only in tests, because the model is too large for CI; the extraction quality itself is evaluated in `ai/eval` (MED-34).

## Video

`E2E_VIDEO=1` records the run, slowed down (`E2E_SLOWMO`, default 600 ms per action), into `test-results/`. That is how the demo video of the flow was made.

## CI

`.github/workflows/e2e.yml` runs the demo scenario on every pull request, and the API scenario once the branch has the backend (after the chains are merged into `dev`). A failed run uploads the Playwright report, the trace and the API log.

`accessibility.spec.ts` (MED-50): every main screen in Russian and English passes the WCAG 2.1 AA checks of axe-core; switching the language keeps typed text; the patient's and the doctor's main flows are completed with the keyboard alone. Demo data only; see `docs/languages-and-accessibility.md`.

`click-count.spec.ts` (MED-51, NFR-12): counts the clicks of the main doctor flow from the patient list (open, record, check, decide) for a safe medicine and for an accepted risk; the result is in `docs/usability/results.md`. Demo data only.
