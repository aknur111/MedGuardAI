// Where the doctor's home and patient list get their data: the fake data in demo
// mode, the API otherwise. Both screens only use these functions, so a patient id
// always comes from the same source as the patient it opens.

import { useSyncExternalStore } from "react";
import { api, USE_MOCKS } from "./api";
import { MOCK_DAY, MOCK_NOW, MOCK_PATIENTS, MOCK_TODAY } from "./mock";
import { filterPatients, type PatientListItem, type PatientStatus } from "./patients";
import { currentLang, tr } from "@/lib/i18n";

export type PatientRow = PatientListItem & { reason?: string };

export type Preview = {
  id: number;
  full_name: string;
  birth_date: string | null;
  reason: string | null;
  allergies: string[];
  chronic: string[];
  medicines: string[];
  lastVisit: string | null;
  note: string | null;
};

export type DaySlot = { time: string; patientId: number; patient: string; kind: string | null };
export type Day = { date: string; isToday: boolean; now: string; slots: DaySlot[] };

function pad(n: number) {
  return String(n).padStart(2, "0");
}

// Today's date in the browser's time zone, YYYY-MM-DD.
export function todayISO(): string {
  if (USE_MOCKS) return MOCK_TODAY;
  const now = new Date();
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

const noSubscription = () => () => {};

// Today's date for rendering. The clock is read in the browser only: during the
// prerender the value is null, so the page does not keep the build day.
export function useToday(): string | null {
  return useSyncExternalStore(noSubscription, todayISO, () => (USE_MOCKS ? MOCK_TODAY : null));
}

let clientNow: number | null = null;
function nowSnapshot(): number {
  // One value per page load, so that React sees a stable snapshot.
  // The demo data describe one fixed working day.
  clientNow ??= USE_MOCKS ? Date.parse(`${MOCK_TODAY}T${MOCK_NOW}:00+05:00`) : Date.now();
  return clientNow;
}

// The current time for rendering, read in the browser only (null during the prerender).
export function useNow(): number | null {
  return useSyncExternalStore(noSubscription, nowSnapshot, () => null);
}

function nowHHMM(): string {
  if (USE_MOCKS) return MOCK_NOW;
  const now = new Date();
  return `${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

// "2027-01-11T09:30:00+05:00" -> local date and time of the browser.
function localParts(iso: string): { date: string; time: string } {
  const at = new Date(iso);
  return {
    date: `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`,
    time: `${pad(at.getHours())}:${pad(at.getMinutes())}`,
  };
}

const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];

const MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export function dateText(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  return `${d} ${(currentLang() === "en" ? MONTHS_EN : MONTHS)[m - 1]} ${y}`;
}

export async function loadPatients(query: string, status: PatientStatus | "all"): Promise<{ total: number; items: PatientRow[] }> {
  if (USE_MOCKS) {
    const items = filterPatients(MOCK_PATIENTS, query, status);
    return { total: items.length, items };
  }
  return api.listPatients(query, status === "all" ? undefined : status);
}

export async function loadPreview(id: number): Promise<Preview> {
  if (USE_MOCKS) {
    const p = MOCK_PATIENTS.find((patient) => patient.id === id);
    if (!p) throw new Error(tr("Пациент не найден"));
    return { ...p, birth_date: p.birth_date };
  }
  const [patient, history] = await Promise.all([api.patient(id), api.patientHistory(id)]);
  const active = history.filter((entry) => entry.status === "active");
  const text = (entry: (typeof active)[number]) =>
    [entry.title, entry.details, entry.code].filter(Boolean).join(entry.kind === "condition" ? " " : ", ");
  const visits = history.filter((entry) => entry.source === "visit_record").map((entry) => entry.recorded_at).sort();
  const last = visits.at(-1);
  return {
    id: patient.id,
    full_name: patient.full_name,
    birth_date: patient.birth_date,
    reason: null,
    allergies: active.filter((e) => e.kind === "allergy").map(text),
    chronic: active.filter((e) => e.kind === "condition").map(text),
    medicines: active.filter((e) => e.kind === "medication").map(text),
    lastVisit: last ? dateText(localParts(last).date) : null,
    note: null,
  };
}

// The doctor's booked appointments (FR-12): today, or the next day with any within a week.
export async function loadDay(): Promise<Day> {
  if (USE_MOCKS) {
    const slots = MOCK_DAY.map((slot) => ({
      time: slot.time,
      patientId: slot.patientId,
      patient: MOCK_PATIENTS.find((p) => p.id === slot.patientId)?.full_name ?? "",
      kind: slot.kind,
    }));
    return { date: MOCK_TODAY, isToday: true, now: MOCK_NOW, slots };
  }
  const today = todayISO();
  const rows = await api.doctorAppointments(today, 7);
  const parts = rows.map((row) => ({ row, ...localParts(row.starts_at) }));
  const date = parts.find((part) => part.date >= today)?.date ?? today;
  const isToday = date === today;
  return {
    date,
    isToday,
    now: isToday ? nowHHMM() : "00:00",
    slots: parts
      .filter((part) => part.date === date)
      .map((part) => ({ time: part.time, patientId: part.row.patient_id, patient: part.row.patient, kind: null })),
  };
}
