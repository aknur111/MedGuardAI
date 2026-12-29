// The administrator's screens (FR-39 to FR-44): types after backend/app/api/admin.py
// and journals.py, labels, and one function per call that answers from the demo data
// or from the API. Nothing here holds a patient name, contact or clinical field (FR-02).

import { API_URL, ApiError, request, USE_MOCKS } from "./api";
import { MOCK_TODAY } from "./mock";
import type { Role } from "./roles";
import { clearSession, readSession, replaceToken } from "./session";
import { labels, tr } from "@/lib/i18n";

export type ClinicCounts = {
  clinic_id: number;
  name: string;
  city: string;
  doctors: number;
  active_users: number;
  signed_in_30_days: number;
};
export type StatisticsOut = { clinics_total: number; clinics: ClinicCounts[] };

export type DoctorAccount = { doctor_id: number; name: string; specialty: string; active: boolean };
export type ClinicDoctors = { clinic_id: number; name: string; city: string; doctors: DoctorAccount[] };

export type Result = "success" | "failure";
export type LoginRow = { time: string; user: string | null; role: Role | null; result: Result };
export type EventRow = LoginRow & { action: string; object_type: string | null };
export type JournalKind = "logins" | "events";

export type Filters = {
  clinic_id: number | null;
  role: Role | null;
  date_from: string; // YYYY-MM-DD or ""
  date_to: string;
  result: Result | null;
};

export const NO_FILTERS: Filters = { clinic_id: null, role: null, date_from: "", date_to: "", result: null };
export const PAGE = 50;

// --- Texts ----------------------------------------------------------------------

export const ROLE_TEXT: Record<Role, string> = labels({
  doctor: "Врач",
  patient: "Пациент",
  administrator: "Администратор",
});

// Every action that backend/app writes with audit.record. An unknown one is shown as is.
export const ACTION_TEXT: Record<string, string> = labels({
  sign_in: "Вход",
  sign_out: "Выход",
  register: "Регистрация",
  profile_change: "Изменён профиль",
  list_patients: "Список пациентов",
  open_record: "Открыта карта",
  add_entry: "Запись в истории",
  edit_entry: "Изменена запись истории",
  withdraw_entry: "Запись истории отозвана",
  confirm_entry: "Запись подтверждена",
  correct_entry: "Запись исправлена",
  reject_entry: "Запись отклонена",
  stop_medicine: "Препарат отменён",
  create_visit: "Создан приём",
  edit_visit: "Изменён приём",
  extract_entities: "Распознавание записи",
  reject_entity: "Отклонена находка",
  safety_check: "Проверка назначения",
  accept_risk: "Риск принят",
  change_after_alert: "Изменено после предупреждения",
  cancel_after_alert: "Отменено после предупреждения",
  explain_alert: "Объяснение предупреждения",
  create_schedule: "Создано расписание",
  edit_schedule: "Изменено расписание",
  approve_schedule: "Расписание утверждено",
  publish_slots: "Опубликованы слоты",
  change_slot: "Изменён слот",
  remove_slot: "Удалён слот",
  book: "Запись на приём",
  cancel_booking: "Отмена записи",
  questionnaire: "Анкета перед приёмом",
  activate_account: "Доступ включён",
  deactivate_account: "Доступ отключён",
  export_journal: "Выгрузка журнала",
});

export const OBJECT_TEXT: Record<string, string> = labels({
  alert: "Предупреждение",
  appointment: "Приём",
  doctor: "Расписание врача",
  event_journal: "Журнал событий",
  history_entry: "Запись истории",
  login_journal: "Журнал входов",
  patient: "Карта пациента",
  prescription: "Назначение",
  schedule: "Расписание приёма",
  slot: "Слот",
  user: "Учётная запись",
  visit: "Приём",
});

// The colour group of an action's pill, after prototype page 22.
export type Tone = "red" | "teal" | "amber" | "blue" | "grey";
export function actionTone(action: string): Tone {
  if (["safety_check", "accept_risk", "open_record", "deactivate_account"].includes(action)) return "red";
  if (["book", "publish_slots", "approve_schedule", "activate_account", "create_visit"].includes(action)) return "teal";
  if (action.startsWith("cancel") || action.includes("withdraw") || action === "remove_slot") return "amber";
  if (action.includes("profile") || action.includes("register") || action.includes("entry")) return "blue";
  return "grey";
}

export function actionText(action: string): string {
  return ACTION_TEXT[action] ?? action;
}

export function objectText(object: string | null): string {
  return object ? (OBJECT_TEXT[object] ?? object) : "—";
}

// "2026-10-21T14:40:05.123+05:00" -> "21.10.2026 14:40". The API sends the clinics'
// local time, so the text is read as it is and the browser's time zone does not matter.
export function journalTime(iso: string): string {
  const [day, time = ""] = iso.split("T");
  const [y, m, d] = day.split("-");
  return `${d}.${m}.${y} ${time.slice(0, 5)}`;
}

export function journalQuery(filters: Filters, extra: Record<string, number> = {}): string {
  const params = new URLSearchParams();
  if (filters.clinic_id !== null) params.set("clinic_id", String(filters.clinic_id));
  if (filters.role) params.set("role", filters.role);
  if (filters.date_from) params.set("date_from", filters.date_from);
  if (filters.date_to) params.set("date_to", filters.date_to);
  if (filters.result) params.set("result", filters.result);
  for (const [key, value] of Object.entries(extra)) params.set(key, String(value));
  const text = params.toString();
  return text ? `?${text}` : "";
}

export function filterError(filters: Filters): string | null {
  if (filters.date_from && filters.date_to && filters.date_from > filters.date_to) {
    return tr("Дата «с» позже даты «по»");
  }
  return null;
}

// The same columns and values as backend/app/api/journals.py _csv, so the demo
// export matches the real one.
export const LOGIN_COLUMNS = ["time", "user", "role", "result"] as const;
export const EVENT_COLUMNS = ["time", "user", "role", "action", "object_type", "result"] as const;

function csvCell(value: unknown): string {
  const text = value === null || value === undefined ? "" : String(value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function toCsv(columns: readonly string[], rows: Record<string, unknown>[]): string {
  const lines = [columns.join(",")];
  for (const row of rows) lines.push(columns.map((c) => csvCell(row[c])).join(","));
  return lines.join("\n") + "\n";
}

// --- Demo data --------------------------------------------------------------------

type MockEvent = EventRow & { clinic_id: number | null };

const MOCK_CLINICS: ClinicDoctors[] = [
  {
    clinic_id: 1,
    name: "Демо-клиника № 1",
    city: "Астана",
    doctors: [
      { doctor_id: 1, name: "Айнур Серікқызы", specialty: "Терапевт", active: true },
      { doctor_id: 2, name: "Мадина Касымова", specialty: "Кардиолог", active: true },
      { doctor_id: 3, name: "Данияр Оспанов", specialty: "Эндокринолог", active: true },
      { doctor_id: 4, name: "Сауле Нурпеисова", specialty: "Невролог", active: false },
    ],
  },
  {
    clinic_id: 2,
    name: "Демо-клиника № 2",
    city: "Астана",
    doctors: [
      { doctor_id: 5, name: "Бауыржан Ахметов", specialty: "Терапевт", active: true },
      { doctor_id: 6, name: "Гульнара Ермекова", specialty: "Кардиолог", active: true },
      { doctor_id: 7, name: "Ерлан Жумабаев", specialty: "Невролог", active: true },
    ],
  },
  {
    clinic_id: 3,
    name: "Демо-клиника № 3",
    city: "Караганда",
    doctors: [
      { doctor_id: 8, name: "Асель Тулегенова", specialty: "Терапевт", active: true },
      { doctor_id: 9, name: "Нурлан Смагулов", specialty: "Эндокринолог", active: true },
    ],
  },
];

const MOCK_USERS = [
  { user: "u-3f9a1c07e2", role: "doctor", clinic: 1 },
  { user: "u-8b21d4aa90", role: "doctor", clinic: 1 },
  { user: "u-c4e77f1b35", role: "doctor", clinic: 2 },
  { user: "u-19d0b6e5c2", role: "doctor", clinic: 3 },
  { user: "u-a62f08c9d1", role: "patient", clinic: 1 },
  { user: "u-5e3b97a40f", role: "patient", clinic: 2 },
  { user: "u-d7c15e2b68", role: "patient", clinic: 3 },
  { user: "u-0f4a6d93be", role: "patient", clinic: 1 },
  { user: "u-b2e84c1f7a", role: "administrator", clinic: null },
] as const;

const MOCK_ACTIONS: Record<"doctor" | "patient" | "administrator", [string, string | null][]> = {
  doctor: [
    ["open_record", "patient"],
    ["safety_check", "prescription"],
    ["accept_risk", "alert"],
    ["create_visit", "visit"],
    ["approve_schedule", "schedule"],
    ["publish_slots", "doctor"],
  ],
  patient: [
    ["book", "appointment"],
    ["cancel_booking", "appointment"],
    ["add_entry", "history_entry"],
    ["profile_change", "user"],
  ],
  administrator: [["export_journal", "event_journal"]],
};

function pad(n: number) {
  return String(n).padStart(2, "0");
}

function mockEvents(): MockEvent[] {
  // A fixed pseudo-random journal of three days before the demo day, newest first.
  let seed = 49;
  const next = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
  const rows: MockEvent[] = [];
  const end = new Date(`${MOCK_TODAY}T14:45:00Z`).getTime();
  let at = end;
  for (let i = 0; i < 90; i += 1) {
    at -= Math.floor(4 + next() * 40) * 60_000;
    const stamp = new Date(at);
    const time = `${stamp.toISOString().slice(0, 10)}T${pad(stamp.getUTCHours())}:${pad(stamp.getUTCMinutes())}:00+05:00`;
    const who = MOCK_USERS[Math.floor(next() * MOCK_USERS.length)];
    const signIn = next() < 0.35;
    if (signIn) {
      const unknown = next() < 0.06;
      const failed = unknown || next() < 0.15;
      rows.push({
        time,
        user: unknown ? null : who.user,
        role: unknown ? null : who.role,
        action: "sign_in",
        object_type: null,
        result: failed ? "failure" : "success",
        clinic_id: unknown ? null : who.clinic,
      });
    } else {
      const choices = MOCK_ACTIONS[who.role];
      const [action, object_type] = choices[Math.floor(next() * choices.length)];
      rows.push({ time, user: who.user, role: who.role, action, object_type, result: "success", clinic_id: who.clinic });
    }
  }
  return rows;
}

const mock = { clinics: MOCK_CLINICS.map((c) => ({ ...c, doctors: c.doctors.map((d) => ({ ...d })) })), events: mockEvents() };

export function mockFilter(rows: MockEvent[], filters: Filters): MockEvent[] {
  return rows.filter(
    (row) =>
      (filters.clinic_id === null || row.clinic_id === filters.clinic_id) &&
      (filters.role === null || row.role === filters.role) &&
      (!filters.date_from || row.time.slice(0, 10) >= filters.date_from) &&
      (!filters.date_to || row.time.slice(0, 10) <= filters.date_to) &&
      (filters.result === null || row.result === filters.result),
  );
}

function mockRows(kind: JournalKind, filters: Filters): EventRow[] {
  const rows = mockFilter(mock.events, filters).filter((row) => kind === "events" || row.action === "sign_in");
  return rows.map((row) => ({
    time: row.time,
    user: row.user,
    role: row.role,
    action: row.action,
    object_type: row.object_type,
    result: row.result,
  }));
}

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// --- Calls ------------------------------------------------------------------------

function token(): string {
  const session = readSession();
  if (!session) throw new ApiError(401, tr("Войдите снова"));
  return session.token;
}

export async function statistics(): Promise<StatisticsOut> {
  if (USE_MOCKS) {
    await wait(150);
    const signedIn = new Set(mock.events.filter((e) => e.action === "sign_in" && e.result === "success").map((e) => e.user));
    const clinics = mock.clinics.map((c) => {
      const users = MOCK_USERS.filter((u) => u.clinic === c.clinic_id);
      return {
        clinic_id: c.clinic_id,
        name: c.name,
        city: c.city,
        doctors: c.doctors.length,
        active_users: c.doctors.filter((d) => d.active).length + users.filter((u) => u.role === "patient").length,
        signed_in_30_days: users.filter((u) => signedIn.has(u.user)).length,
      };
    });
    return { clinics_total: clinics.length, clinics };
  }
  return request<StatisticsOut>("/admin/statistics", { token: token() });
}

export async function clinicsWithDoctors(): Promise<ClinicDoctors[]> {
  if (USE_MOCKS) {
    await wait(150);
    return mock.clinics.map((c) => ({ ...c, doctors: c.doctors.map((d) => ({ ...d })) }));
  }
  return request<ClinicDoctors[]>("/admin/clinics", { token: token() });
}

export async function setActivation(doctorId: number, active: boolean): Promise<DoctorAccount> {
  if (USE_MOCKS) {
    await wait(200);
    for (const clinic of mock.clinics) {
      const doctor = clinic.doctors.find((d) => d.doctor_id === doctorId);
      if (doctor) {
        if (doctor.active !== active) {
          mock.events.unshift({
            time: `${MOCK_TODAY}T09:18:00+05:00`,
            user: "u-b2e84c1f7a",
            role: "administrator",
            action: active ? "activate_account" : "deactivate_account",
            object_type: "user",
            result: "success",
            clinic_id: null,
          });
        }
        doctor.active = active;
        return { ...doctor };
      }
    }
    throw new ApiError(404, "No such doctor");
  }
  return request<DoctorAccount>(`/admin/doctors/${doctorId}/activation`, {
    method: "POST",
    body: { active },
    token: token(),
  });
}

export async function journal(kind: JournalKind, filters: Filters, offset = 0): Promise<EventRow[]> {
  if (USE_MOCKS) {
    await wait(150);
    return mockRows(kind, filters).slice(offset, offset + PAGE);
  }
  const rows = await request<(LoginRow & Partial<EventRow>)[]>(
    `/admin/journal/${kind}${journalQuery(filters, { limit: PAGE, offset })}`,
    { token: token() },
  );
  return rows.map((row) => ({ ...row, action: row.action ?? "sign_in", object_type: row.object_type ?? null }));
}

// The CSV of the filtered view. The API needs the bearer token, so the file is
// fetched and handed to the browser as a download rather than opened as a link.
export async function exportCsv(kind: JournalKind, filters: Filters): Promise<{ name: string; text: string }> {
  const name = kind === "logins" ? "login-journal.csv" : "event-journal.csv";
  if (USE_MOCKS) {
    await wait(150);
    const rows = mockRows(kind, filters);
    mock.events.unshift({
      time: `${MOCK_TODAY}T09:18:00+05:00`,
      user: "u-b2e84c1f7a",
      role: "administrator",
      action: "export_journal",
      object_type: kind === "logins" ? "login_journal" : "event_journal",
      result: "success",
      clinic_id: null,
    });
    return { name, text: toCsv(kind === "logins" ? LOGIN_COLUMNS : EVENT_COLUMNS, rows) };
  }
  let response: Response;
  try {
    response = await fetch(`${API_URL}/admin/journal/${kind}.csv${journalQuery(filters)}`, {
      headers: { Authorization: `Bearer ${token()}` },
    });
  } catch {
    throw new ApiError(0, tr("Сервер недоступен. Проверьте, что backend запущен."));
  }
  const refreshed = response.headers.get("X-Session-Token");
  if (refreshed) replaceToken(refreshed);
  if (response.status === 401) clearSession();
  if (!response.ok) throw new ApiError(response.status, tr("Не удалось выгрузить журнал"));
  return { name, text: await response.text() };
}

export function download({ name, text }: { name: string; text: string }) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
