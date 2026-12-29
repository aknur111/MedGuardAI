// The intake schedule of a regimen (FR-33). Types follow backend/app/api/schedules.py.

import type { Meal } from "./scheduleRules";
import { currentLang, labels } from "./i18n";

export type ScheduleStatus = "draft" | "approved" | "superseded";

export type ScheduleItem = {
  id: number;
  prescription_id: number;
  drug: string;
  dose_mg: number;
  meal: Meal;
  times: string[];
  start_date: string;
  end_date: string;
};

export type BlockingAlert = {
  id: number;
  prescription_id: number;
  rule_code: string;
  drug: string;
  conflicting: string;
  mechanism: string;
  recommendation: string;
};

export type ScheduleOut = {
  id: number;
  patient_id: number;
  status: ScheduleStatus;
  start_date: string;
  approved_at: string | null;
  items: ScheduleItem[];
  blocking_alerts: BlockingAlert[];
};

export type ScheduleIn = { prescription_ids: number[]; start_date: string; relations: Record<number, Meal> };

// --- Dates --------------------------------------------------------------------

export function addDays(isoDate: string, days: number): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const at = new Date(Date.UTC(y, m - 1, d + days));
  return at.toISOString().slice(0, 10);
}

export function daysBetween(from: string, to: string): number {
  const [a, b] = [from, to].map((iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)));
  return Math.round((b - a) / 86_400_000);
}

const WEEKDAYS = ["вс", "пн", "вт", "ср", "чт", "пт", "сб"];
const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];

const WEEKDAYS_EN = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export function weekday(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  return (currentLang() === "en" ? WEEKDAYS_EN : WEEKDAYS)[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
}

export function dayMonth(isoDate: string): string {
  return `${Number(isoDate.slice(8, 10))} ${(currentLang() === "en" ? MONTHS_EN : MONTHS)[Number(isoDate.slice(5, 7)) - 1]}`;
}

// "20 — 26 октября", "28 октября — 3 ноября"
export function courseText(start: string, end: string): string {
  if (start === end) return dayMonth(start);
  if (start.slice(0, 7) === end.slice(0, 7)) return `${Number(start.slice(8, 10))} — ${dayMonth(end)}`;
  return `${dayMonth(start)} — ${dayMonth(end)}`;
}

// --- The course ---------------------------------------------------------------

export function courseEnd(schedule: Pick<ScheduleOut, "start_date" | "items">): string {
  return schedule.items.reduce((last, item) => (item.end_date > last ? item.end_date : last), schedule.start_date);
}

export type Intake = { time: string; item: ScheduleItem; dayOfCourse: number; courseDays: number };

// What the patient takes on one day, in time order; finished courses are left out.
export function intakesOn(schedule: ScheduleOut, day: string): Intake[] {
  return schedule.items
    .filter((item) => item.start_date <= day && day <= item.end_date)
    .flatMap((item) =>
      item.times.map((time) => ({
        time,
        item,
        dayOfCourse: daysBetween(item.start_date, day) + 1,
        courseDays: daysBetween(item.start_date, item.end_date) + 1,
      })),
    )
    .sort((a, b) => a.time.localeCompare(b.time) || a.item.drug.localeCompare(b.item.drug));
}

export const STATUS_LABEL: Record<ScheduleStatus, string> = labels({
  draft: "черновик",
  approved: "утверждено",
  superseded: "заменено новым",
});
