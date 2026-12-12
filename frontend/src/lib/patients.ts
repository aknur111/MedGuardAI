// The doctor's patient list (FR-13). The types follow GET /patients of the backend
// (docs/patient-list.md), so that the fake data can later be replaced by the API.

import { normalise } from "./text";

export type PatientStatus = "risk" | "to_check" | "normal";

export const STATUS_LABEL: Record<PatientStatus, string> = {
  risk: "риск",
  to_check: "проверить",
  normal: "норма",
};

export const STATUS_FILTERS: { value: PatientStatus | "all"; label: string }[] = [
  { value: "all", label: "Все" },
  { value: "risk", label: "Риск" },
  { value: "to_check", label: "Проверить" },
  { value: "normal", label: "Норма" },
];

// One item of GET /patients.
export type PatientListItem = {
  id: number;
  full_name: string;
  birth_date: string; // YYYY-MM-DD
  sex: "f" | "m";
  status: PatientStatus;
  next_appointment: string | null; // ISO date and time
};

// What the preview card shows; in the API it comes from GET /patients/{id}/history.
export type PatientPreview = {
  reason: string;
  allergies: string[];
  chronic: string[];
  medicines: string[];
  lastVisit: string | null;
  note: string | null;
};

const STATUS_ORDER: Record<PatientStatus, number> = { risk: 0, to_check: 1, normal: 2 };

// Every word of the query must occur in the full name; the order is risk, to check,
// normal, then by name: the same rules as the backend.
export function filterPatients<T extends PatientListItem>(
  patients: T[],
  query: string,
  status: PatientStatus | "all",
): T[] {
  const words = normalise(query).split(/\s+/).filter(Boolean);
  return patients
    .filter((patient) => status === "all" || patient.status === status)
    .filter((patient) => {
      const name = normalise(patient.full_name);
      return words.every((word) => name.includes(word));
    })
    .sort(
      (a, b) =>
        STATUS_ORDER[a.status] - STATUS_ORDER[b.status] || a.full_name.localeCompare(b.full_name, "ru"),
    );
}

// "2026-10-21T09:30:00" -> "09:30"
export function timeOf(isoDateTime: string | null): string {
  return isoDateTime ? isoDateTime.slice(11, 16) : "—";
}
