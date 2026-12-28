# MedGuard frontend

The web application for the three roles of FR-01: Doctor, Patient and Administrator.
Next.js 16 (App Router) with TypeScript. Built in [MED-26](https://medguard.youtrack.cloud/issue/MED-26).

## Run

Requires Node.js 22.12 or newer.

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. By default the app runs in **demo mode**: any login and password sign in with the role chosen on the sign-in screen, and the screens show fake data.

To sign in against the backend, start the API (see the main README) and run:

```bash
NEXT_PUBLIC_USE_MOCKS=false npm run dev
```

The API must allow the origin `http://localhost:3000` (`CORS_ORIGINS`, already the default of the backend).

| Variable | Default | Meaning |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000` | Where the API runs |
| `NEXT_PUBLIC_USE_MOCKS` | `true` | `false` signs in through `POST /auth/login` |

Copy `.env.example` to `.env.local` to keep your own values.

## Checks

```bash
npm run lint    # ESLint
npm test        # unit tests (Vitest)
npm run test:e2e  # the doctor's flow in the browser (Playwright), see e2e/README.md
npm run build   # type check and production build
```

## Structure

| Path | What it holds |
| --- | --- |
| `src/app/login` | Sign-in screen (prototype page 1) with the role choice |
| `src/app/doctor`, `src/app/patient`, `src/app/admin` | The screens of each role; the layout lets only that role in |
| `src/components/RoleShell.tsx` | Header, navigation of the role, user and sign-out |
| `src/components/Screen.tsx` | Frame of a screen that later tasks fill in |
| `src/components/doctor` | Doctor home (prototype page 2), patient list (page 3), the shared search in the header |
| `src/components/visit` | Visit record (prototype page 5) and confirmation of the extracted entities (page 6) |
| `src/components/check` | Check result (prototype page 7): columns, medicine card with alerts and decisions, medicine search |
| `src/components/schedule` | Intake schedule (prototype page 8): setup, day, week, time editor, approval |
| `src/lib/scheduleRules.ts` | The schedule rules of `backend/app/scheduling.py` (count, interval, meals) for checking an edit before it is sent |
| `src/lib/schedules.ts` | Schedule types and dates of the course |
| `src/components/patient` | Patient screens: registration (prototype page 12), history (13), booking (14), appointments (15), medicines (16) |
| `src/lib/patientData.ts` | The patient's calls (register, history, free slots, booking, appointments, schedules) with demo data and the registration checks |
| `src/lib/prescriptions.ts` | Check types, column of a medicine, decisions, texts of an alert, proposal checks |
| `src/lib/visits.ts` | Visit and extraction types, the note from the form fields, highlighting, the doctor's decisions |
| `src/lib/patients.ts` | Patient list types (as `GET /patients`), search and status filter with the backend's rules |
| `src/lib/api.ts` | API client: sign-in, current user, sign-out; later screens add their calls here |
| `src/lib/session.ts` | The session in browser storage ("Remember me" keeps it after the tab is closed) |
| `src/lib/roles.ts` | Roles, their home pages and navigation |
| `src/lib/mock.ts` | Fake data for demo mode: one working day on 21 October 2026 |
| `src/app/globals.css` | Colour tokens from the prototype palette |

## How the role check works

The session (token, role, name) is kept in `sessionStorage`, or in `localStorage` with "Remember me". Each role's layout renders its page hidden until the browser has read the session: without a session it goes to `/login`, with another role to that role's home. This only decides what is shown; the backend checks the role on every API call (FR-01).

If the chosen role on the sign-in screen does not match the account, the session is closed and a message asks to choose the right role.

The backend refreshes the token in the `X-Session-Token` response header; the API client stores the new token.

## Doctor screens (MED-27)

- **Home** (`/doctor`): the next patient with allergies, chronic conditions and medicines, the four sections and the day by the hour (FR-12). A click on an appointment opens that patient in the list.
- **Patients** (`/doctor/patients`): search by name in the header and the filter Все / Риск / Проверить / Норма (FR-13), with a preview card. The search follows the backend: every word must be in the name, case and ё/е do not matter; the list is ordered risk, to check, normal, then by name.
- The search in the header works on every doctor screen: Enter opens the patient list with the query.

## Visit record (MED-35)

`/doctor/visit`, prototype pages 5 and 6. Requirements FR-16, FR-17, FR-18.

1. **Запись.** The doctor picks the patient (preselected from the home or patient list), writes complaints, vital signs, the examination and the diagnosis. The backend keeps one free-text note (up to 5,000 characters), so the fields become labelled sections of it. The patient's active history is shown on the right (`GET /patients/{id}/history`).
2. **Разобрать запись** saves the note (`POST /patients/{id}/visits`, or `POST /visits/{id}/versions` after a change) and asks the local model for suggestions (`POST /visits/{id}/extract`), with a loading state.
3. **Подтверждение.** The found entities are marked in the text; each one must be confirmed, changed or removed. Medicines and allergies that could not be matched to a substance are marked «не распознан» (FR-19). Negated mentions are listed as not used. Entities can be added by hand, which is also the way to go when the model is unavailable.
4. **Подтвердить и проверить** stays disabled until every suggestion is decided, and only then sends all decisions to `POST /visits/{id}/entities` (rejected ones too, so that the backend records them). **Nothing unconfirmed reaches the history or the check** (FR-18).

Edge cases:
- If the note was changed elsewhere after the extraction, the backend answers 409; the screen asks to analyse again and stores the text on screen as the newest version.
- Renaming a medicine while editing drops the matched substance (it becomes «не распознан»); changing only the dose keeps it.
- A medicine added by hand has no substance id yet: the API has no medicine search for the screen to pick from.

Checked against the real API with the synthetic data (`data/generate_synthetic.py`) and a stand-in for the model that answers in the extraction schema. In demo mode the "extraction" only looks for a few known words.

## Check result (MED-36)

`/doctor/prescriptions` («Рецепты»), prototype page 7. Requirements FR-20, FR-21, FR-27 to FR-29, NFR-11.

- **Найти препарат** searches by brand, Russian generic or Latin name (`GET /drugs?q=`, added in the backend branch `MED-36-drug-search-api`), then takes dose, times a day, days and intake conditions. **Проверить** sends `POST /patients/{id}/prescriptions` (linked to the visit when coming from the visit record) and the result appears at once.
- **Columns:** a medicine goes by its worst alert: critical → «Нельзя», review → «С осторожностью», none → «Можно». A check with missing data is never shown as safe: it goes to «Стоит посмотреть», with the reason. Informational alerts are listed there too and are collapsed (FR-27). An empty column narrows to give the others room.
- **Each alert** (FR-28): level with colour and text, the two items, the action, mechanism and patient factor, and the source with version and date. Long texts are cut to keep 5 alerts on one 1440 × 900 screen (NFR-11); «подробнее» shows the whole text and the model's explanation (`POST /alerts/{id}/explanation`).
- **Decisions:** «Принять риск…» needs a comment (the button stays disabled without one, and the backend refuses it too) and answers every open alert of that medicine with `accept_risk`; «Не назначать» answers them with `cancel` (FR-29). Critical medicines stay in their column after a decision, with the comment shown.
- **Footer:** how many alerts still wait for a decision, back to the visit record, print/PDF; «Составить расписание» is a later task.

Checked against the real API with a synthetic patient (penicillin allergy, gastritis, naproxen): 5 alerts fit without any scrolling; decisions, comments and the audit journal are in the database; `accept_risk` without a comment gets 422.

## Intake schedule (MED-40)

`/doctor/schedule` («Расписание»), prototype page 8. Requirement FR-33. Opened with «Составить расписание» on the check result.

- **Setup:** the checked medicines of the patient (cancelled ones are left out), the meal relation of each (from the intake condition, can be changed) with a preview of the times, and the first day → `POST /patients/{id}/schedules`. A combination that cannot keep the rules is marked before sending.
- **Day:** the intakes of the chosen day in time order, with the meal relation and «day n of m». In a draft a click on an intake opens its times: they are checked with the same rules as the backend while typing (number of intakes, minimum interval also over midnight, meal relation) and saved with `POST /schedules/{id}/times`; the backend checks them again.
- **Week:** the days of the course with a dot per intake; a click shows that day.
- **Approve and send to the patient:** `POST /schedules/{id}/approve`. If a critical alert has no accepted risk, the approval is refused and the alerts are listed with a link to the check screen; afterwards the status is «утверждено» and the times cannot be changed. «Экспорт PDF» prints the page; a real PDF is MED-53.
- Taking marks («принято») from the prototype need the patient app and an API that does not exist yet.

`scheduleRules.ts` gives the same times as the backend's generator for all 108 combinations of meal relation, 1–6 intakes and three substances (checked once against `app.scheduling`).

## Patient screens (MED-48)

Requirements FR-04, FR-05, FR-10, FR-11, FR-35.

- **Создать профиль** (`/register`, link on the sign-in screen): one form with name, date of birth, sex, phone, login, password and consent, checked with the backend's rules before sending → `POST /auth/register`; the patient is signed in and goes to the history. A taken login or phone gets a clear message.
- **Моя история** (`/patient/history`): entries grouped as past illnesses, chronic conditions, allergies and current medicines; each shows its label («со слов пациента», «подтверждено врачом», «из записи приёма») and the date it was recorded (`GET /patients/{id}/history`). The patient adds entries (`POST /patients/{id}/history`) and withdraws own ones (`POST /history/{id}/withdraw`); confirmed entries stay.
- **Записаться** (`/patient/booking`): clinics and specialties from the free slots, ten working days from the nearest free one (each day asked with `GET /slots/free?day=`, because the API answers at most 200 slots), the doctors' free times, then `POST /slots/{id}/book`. A time taken meanwhile gives a message and a fresh list.
- **Мои записи** (`/patient`): upcoming bookings with cancelling after a confirmation (`POST /appointments/{id}/cancel`), past and cancelled ones below (`GET /appointments/mine`).
- **Лекарства** (`/patient/medicines`): only approved schedules, never a draft. The patient view API is MED-53; the screen calls `GET /schedules/mine` and, until it exists, says that the schedule will appear there.
- On sign-in a patient's record id and name come from `GET /auth/me` and `GET /patients/{id}`.

Not in this task: the Telegram field and toggles of the prototype (MED-54), the pre-visit questionnaire (FR-15), marking intakes as taken.
