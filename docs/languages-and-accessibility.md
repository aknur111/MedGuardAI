# Languages and accessibility (MED-50)

Requirements: FR-46, NFR-13, NFR-15.

## Russian and English

- Russian is the default. **RU / EN** in the header of every role, on the sign-in page and on the registration page switches the language.
- The page changes in place: what the user has typed stays (checked in `e2e/accessibility.spec.ts`). The choice is kept in the browser (`localStorage`, key `medguard.lang`), and `<html lang>` follows it.
- Labels are written in Russian in the code and looked up in `frontend/src/lib/en.ts`:
  - in a component, `const t = useT();` then `t("Войти")`, or `t("Врачи: {0}", name)` with values;
  - in helpers called while a component renders, `tr(...)`;
  - tables of labels (statuses, roles, navigation) are wrapped in `labels(...)` and translated when read;
  - counts use `plural(n, ["день", "дня", "дней"], ["day", "days"])`.
- `src/lib/i18n.test.ts` fails when a label of a screen has no English entry, when an English entry contains Cyrillic, or when the `{0}` placeholders differ.
- Not translated, by design:
  - names of people, clinics and cities;
  - notes, diagnoses and other clinical text, which stay in the language they were written in;
  - the text of the visit note sent to the model (it reads Russian);
  - rule texts and explanations that come from the backend.

  Drug names on the patient's medicines screen are Russian in the Russian interface (NFR-15) and generic English names in the English one.

## Accessibility (WCAG 2.1 AA)

- `e2e/accessibility.spec.ts` runs axe-core with the WCAG 2.0/2.1 A and AA rules on every main screen of the three roles, plus sign-in and registration, in both languages.
- Fixes found by it:
  - the muted grey text `#6b7385` → `#5a6274` (4.2:1 → at least 4.9:1 on every background used);
  - amber text `#a86d00` → `#8a5a00`;
  - grey `#9aa2b2` → `#6b7385`;
  - blue text on light backgrounds now uses `--color-info-text` (`#2c5fb5`);
  - the day timeline buttons and the RU / EN buttons now have accessible names that include their visible text.
- Keyboard: two tests complete the main flows with Tab, arrows, Enter and Escape only. The patient signs in, adds an allergy and books a time. The doctor finds a patient, writes and confirms the visit note, checks a medicine in the search panel and closes it with Escape. Every control in the way is reached with Tab, and focus is always visible (`:focus-visible` outline).

How to run:

```bash
cd frontend
npx playwright test e2e/accessibility.spec.ts
```

The accessibility tests use the demo data; with `E2E_MODE=api` they are skipped.
