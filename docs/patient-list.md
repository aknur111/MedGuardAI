# Doctor patient list and history at the appointment (MED-41)

Requirements: FR-13 (patient list with search and status), FR-06 (full history with source
labels at the appointment), UC-10, UC-11.

## Patient list

`GET /patients?q=&status=&limit=50&offset=0`, doctors only.

- **Who is listed.** The patients of the doctor's clinic and the patients with an active
  booking with a doctor of that clinic: exactly the set `accessible_patient` lets the
  doctor open. A cancelled booking takes the patient off the list again.
- **Search.** Every word of `q` must occur in the full name; case and ё/е do not matter,
  `%` and `_` are taken literally.
- **Status**, computed in the query, so that the filter and paging work on it:
  - `risk`: a critical alert that no doctor has answered, or a critical risk a doctor
    accepted (it stays in the regimen);
  - `to_check`: a review-level alert that no doctor has answered, a patient-reported
    history entry not yet confirmed by a doctor, or a check that could not be completed
    (NFR-04): a prescription checked with missing data (`insufficient_data` or gaps), a
    medicine or allergy not mapped to a substance, or a diagnosis without an ICD-10 code;
  - `normal`: none of the above, so "normal" never hides a check that could not be done.
  - Alerts of a prescription the doctor cancelled no longer count.
- **Order.** Risk first, then to check, then normal, each by name.
- **Answer.** `{total, items: [{id, full_name, birth_date, sex, status, next_appointment}]}`;
  `next_appointment` is the next booked slot with a doctor of the clinic.
- **Journal.** One `list_patients` event per request, without patient ids. Opening a record
  (`GET /patients/{id}`, `/patients/{id}/history`) stays the per-patient `open_record`
  event.

## History at the appointment

`GET /patients/{id}/history` (MED-45) already returns every entry with its source label
(`patient_reported`, `doctor_confirmed`, `visit_record`) and journals the opening; MED-41
adds the FR-06 acceptance test for it on synthetic data.

## Tests

`backend/tests/test_patient_list.py`:

- only the own clinic, plus patients who booked there until the booking is cancelled;
  patients and the administrator get 403;
- search by name: case, ё, several words, literal wildcards;
- status for an open, an accepted and a changed critical alert, an open review alert and
  an unconfirmed patient entry; confirming the entry makes the patient normal; filter and
  order; an unknown status gives 422;
- `to_check` for an unmapped medicine, an unmapped allergy, a diagnosis without a code and
  a prescription checked with missing data; withdrawn entries do not count; cancelling a
  prescription takes the patient out of `risk`;
- the list is journalled once without patient ids; paging;
- **10,000 patients: search and the status filter each answer in under a second**
  (FR-13 acceptance);
- **FR-06 acceptance:** for 10 random synthetic patients every stored history entry is
  returned with its source label, and each opening creates an `open_record` event.

The screens (patient list, history book) belong to the frontend tasks.
