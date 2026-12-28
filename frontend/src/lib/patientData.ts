// The patient's own screens (FR-04, FR-05, FR-10, FR-11, FR-35): types after
// backend/app/api/auth.py, history.py, slots.py, appointments.py and schedules.py, and
// one function per call that answers from the demo data or from the API.

import { api, ApiError, request, USE_MOCKS } from "./api";
import { MOCK_TODAY } from "./mock";
import type { HistoryItem } from "./patients";
import { readSession } from "./session";
import type { ScheduleOut } from "./schedules";
import { addDays } from "./schedules";
import { labels, tr } from "@/lib/i18n";

export type Sex = "f" | "m";

export type RegisterIn = { login: string; password: string; full_name: string; birth_date: string; sex: Sex; phone: string };
export type RegisteredOut = { access_token: string; token_type: string; role: "patient"; patient_id: number };

export type EntryKind = HistoryItem["kind"];
export type EntryIn = { kind: EntryKind; title: string; details: string | null };

export type FreeSlot = {
  id: number;
  starts_at: string;
  ends_at: string;
  doctor_id: number;
  doctor: string;
  specialty: string;
  clinic_id: number;
  clinic: string;
};

export type Appointment = {
  id: number;
  slot_id: number;
  status: "booked" | "cancelled";
  starts_at: string;
  ends_at: string;
  doctor: string;
  specialty: string;
  clinic: string;
};

// --- Texts ----------------------------------------------------------------------

export const SPECIALTY_LABEL: Record<string, string> = labels({
  Therapist: "Терапевт",
  Cardiologist: "Кардиолог",
  Endocrinologist: "Эндокринолог",
  Neurologist: "Невролог",
});

export function specialtyText(value: string): string {
  // The synthetic data stores the specialty in Russian, the API may send it in English.
  return SPECIALTY_LABEL[value] ?? tr(value);
}

export const SOURCE_LABEL: Record<HistoryItem["source"], string> = labels({
  patient_reported: "со слов пациента",
  doctor_confirmed: "подтверждено врачом",
  visit_record: "из записи приёма",
});

// --- Checks of the registration form, the same rules as the backend ---------------

// "8 701 555 12 34" -> "+77015551234"; null when it is not a phone number.
export function normalisePhone(value: string): string | null {
  if ([...value].some((ch) => !"0123456789+()- ".includes(ch))) return null;
  let digits = value.replace(/\D/g, "");
  if (digits.length === 11 && digits.startsWith("8")) digits = "7" + digits.slice(1);
  return digits.length >= 10 && digits.length <= 15 ? `+${digits}` : null;
}

export function registerErrors(form: RegisterIn & { consent: boolean }, today: string): Partial<Record<keyof RegisterIn | "consent", string>> {
  const errors: Partial<Record<keyof RegisterIn | "consent", string>> = {};
  if (form.full_name.trim().length < 2) errors.full_name = tr("Введите фамилию и имя");
  if (!form.birth_date) errors.birth_date = tr("Укажите дату рождения");
  else if (form.birth_date < "1900-01-01" || form.birth_date > today) errors.birth_date = tr("Проверьте дату рождения");
  if (!normalisePhone(form.phone)) errors.phone = tr("Номер из 10–15 цифр, например +7 701 555 12 34");
  if (!/^[A-Za-z0-9._@+-]{3,120}$/.test(form.login)) errors.login = tr("Латиница, цифры и . _ @ + -, от 3 знаков");
  if (form.password.length < 8) errors.password = tr("Не короче 8 знаков");
  if (form.password.length > 128) errors.password = tr("Не длиннее 128 знаков");
  if (!form.consent) errors.consent = tr("Без согласия врач не увидит вашу историю");
  return errors;
}

// --- Local time of an ISO date-time ---------------------------------------------------

function pad(n: number) {
  return String(n).padStart(2, "0");
}

export function localDate(iso: string): string {
  const at = new Date(iso);
  return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`;
}

export function localTime(iso: string): string {
  const at = new Date(iso);
  return `${pad(at.getHours())}:${pad(at.getMinutes())}`;
}

// --- Demo data ----------------------------------------------------------------------

const mock = {
  history: [] as HistoryItem[],
  slots: [] as FreeSlot[],
  appointments: [] as Appointment[],
  schedules: [] as ScheduleOut[],
  nextId: 70_000,
  ready: false,
};

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function mockFail(status: number, message: string): never {
  throw new ApiError(status, message);
}

function seed() {
  if (mock.ready) return;
  mock.ready = true;
  const entry = (kind: EntryKind, title: string, details: string | null, source: HistoryItem["source"], year: string): HistoryItem => ({
    id: mock.nextId++,
    kind,
    title,
    code: null,
    code_name: null,
    drug_id: null,
    details,
    source,
    status: "active",
    mapped: true,
    recorded_at: `${year}-04-05T10:00:00+05:00`,
    replaces_id: null,
  });
  mock.history = [
    entry("past_illness", "Острый синусит", null, "doctor_confirmed", "2024"),
    entry("past_illness", "ОРВИ", "ноябрь 2025", "patient_reported", "2025"),
    entry("condition", "Гастрит, K29.5", "с 2022", "doctor_confirmed", "2022"),
    entry("allergy", "Пенициллин", "крапивница, 2013", "doctor_confirmed", "2013"),
    entry("medication", "Цетиризин 10 мг", "при обострении ринита", "patient_reported", "2026"),
  ];
  const doctors = [
    { doctor_id: 1, doctor: "Айнур Серікқызы", specialty: "Therapist", clinic_id: 1, clinic: "Демо-клиника № 1" },
    { doctor_id: 2, doctor: "Мадина Касымова", specialty: "Cardiologist", clinic_id: 1, clinic: "Демо-клиника № 1" },
    { doctor_id: 3, doctor: "Данияр Оспанов", specialty: "Neurologist", clinic_id: 2, clinic: "Демо-клиника № 2" },
  ];
  for (let day = 1; day <= 6; day++) {
    const date = addDays(MOCK_TODAY, day);
    doctors.forEach((d, i) => {
      for (const time of ["09:00", "09:30", "10:00", "11:30", "14:00", "15:30"].slice(i, i + 4 + (day % 2))) {
        mock.slots.push({ ...d, id: mock.nextId++, starts_at: `${date}T${time}:00+05:00`, ends_at: `${date}T${time}:00+05:00` });
      }
    });
  }
  mock.appointments = [
    { id: mock.nextId++, slot_id: 0, status: "booked", starts_at: `${addDays(MOCK_TODAY, -200)}T10:30:00+05:00`, ends_at: "", doctor: "Айнур Серікқызы", specialty: "Therapist", clinic: "Демо-клиника № 1" },
  ];
  // One approved schedule and one draft: the patient must see only the approved one.
  const item = (drug: string, dose: number, meal: ScheduleOut["items"][number]["meal"], times: string[], days: number) => ({
    id: mock.nextId++,
    prescription_id: mock.nextId++,
    drug,
    dose_mg: dose,
    meal,
    times,
    start_date: addDays(MOCK_TODAY, -1),
    end_date: addDays(MOCK_TODAY, days - 2),
  });
  mock.schedules = [
    { id: 1, patient_id: 1, status: "approved", start_date: addDays(MOCK_TODAY, -1), approved_at: `${addDays(MOCK_TODAY, -1)}T12:00:00+05:00`, blocking_alerts: [], items: [item("omeprazole", 20, "before_meal", ["07:30"], 7), item("azithromycin", 500, "any", ["10:00"], 3), item("paracetamol", 500, "after_meal", ["08:30", "13:30", "19:30"], 5), item("cetirizine", 10, "bedtime", ["22:00"], 7)] },
    { id: 2, patient_id: 1, status: "draft", start_date: MOCK_TODAY, approved_at: null, blocking_alerts: [], items: [item("ibuprofen", 400, "after_meal", ["08:30", "19:30"], 3)] },
  ];
}

// --- Calls ----------------------------------------------------------------------------

function token(): string {
  const session = readSession();
  if (!session) throw new ApiError(401, tr("Войдите снова"));
  return session.token;
}

export async function register(body: RegisterIn): Promise<RegisteredOut> {
  if (USE_MOCKS) {
    await wait(300);
    // A new demo patient starts with an empty history and no bookings.
    seed();
    mock.history = [];
    mock.appointments = [];
    return { access_token: "mock-patient", token_type: "bearer", role: "patient", patient_id: 1 };
  }
  return request("/auth/register", { method: "POST", body });
}

// The patient's own record id: kept in the session, else asked from /auth/me.
export async function myPatientId(): Promise<number> {
  const session = readSession();
  if (session?.patientId) return session.patientId;
  if (USE_MOCKS) return 1;
  const me = await api.me(token());
  if (!me.patient_id) throw new ApiError(409, tr("Сначала создайте профиль пациента"));
  return me.patient_id;
}

export async function myHistory(): Promise<HistoryItem[]> {
  if (USE_MOCKS) {
    seed();
    await wait(150);
    return structuredClone(mock.history);
  }
  return api.patientHistory(await myPatientId());
}

export async function addEntry(body: EntryIn): Promise<HistoryItem> {
  if (USE_MOCKS) {
    seed();
    await wait(200);
    const row: HistoryItem = { id: mock.nextId++, kind: body.kind, title: body.title, code: null, code_name: null, drug_id: null, details: body.details, source: "patient_reported", status: "active", mapped: true, recorded_at: new Date().toISOString(), replaces_id: null };
    mock.history.push(row);
    return structuredClone(row);
  }
  return request(`/patients/${await myPatientId()}/history`, { method: "POST", body, token: token() });
}

export async function withdrawEntry(id: number): Promise<HistoryItem> {
  if (USE_MOCKS) {
    seed();
    await wait(150);
    const row = mock.history.find((e) => e.id === id) ?? mockFail(403, "No access to this entry");
    if (row.source !== "patient_reported") mockFail(409, "Only an entry the patient reported can be changed");
    row.status = "withdrawn";
    return structuredClone(row);
  }
  return request(`/history/${id}/withdraw`, { method: "POST", token: token() });
}

// The backend answers at most 200 slots, so a day is asked for on its own.
export async function freeSlots(day?: string): Promise<FreeSlot[]> {
  if (USE_MOCKS) {
    seed();
    await wait(200);
    const taken = new Set(mock.appointments.filter((a) => a.status === "booked").map((a) => a.slot_id));
    return mock.slots.filter((s) => !taken.has(s.id) && (!day || localDate(s.starts_at) === day));
  }
  return request(`/slots/free${day ? `?day=${day}` : ""}`, { token: token() });
}

export async function book(slotId: number): Promise<Appointment> {
  if (USE_MOCKS) {
    seed();
    await wait(300);
    const slot = mock.slots.find((s) => s.id === slotId) ?? mockFail(409, "This time is not available");
    if (mock.appointments.some((a) => a.status === "booked" && a.slot_id === slotId)) mockFail(409, "This time is already booked");
    if (mock.appointments.some((a) => a.status === "booked" && a.starts_at === slot.starts_at)) mockFail(409, "You already have a booking at this time");
    const row: Appointment = { id: mock.nextId++, slot_id: slot.id, status: "booked", starts_at: slot.starts_at, ends_at: slot.ends_at, doctor: slot.doctor, specialty: slot.specialty, clinic: slot.clinic };
    mock.appointments.push(row);
    return structuredClone(row);
  }
  return request(`/slots/${slotId}/book`, { method: "POST", token: token() });
}

export async function myAppointments(): Promise<Appointment[]> {
  if (USE_MOCKS) {
    seed();
    await wait(150);
    return structuredClone(mock.appointments);
  }
  return request("/appointments/mine", { token: token() });
}

export async function cancelAppointment(id: number): Promise<Appointment> {
  if (USE_MOCKS) {
    seed();
    await wait(200);
    const row = mock.appointments.find((a) => a.id === id) ?? mockFail(403, "No access to this appointment");
    row.status = "cancelled";
    return structuredClone(row);
  }
  return request(`/appointments/${id}/cancel`, { method: "POST", token: token() });
}

// The approved schedules of the patient (FR-35). The patient view API is MED-53; until
// it exists, the screen says so. Whatever the answer, only approved schedules are shown.
export async function mySchedules(): Promise<ScheduleOut[] | "not_available"> {
  if (USE_MOCKS) {
    seed();
    await wait(150);
    return structuredClone(mock.schedules).filter((s) => s.status === "approved");
  }
  try {
    const list = await request<ScheduleOut[]>("/schedules/mine", { token: token() });
    return list.filter((s) => s.status === "approved");
  } catch (error) {
    // 422: the path is read as GET /schedules/{schedule_id} until the endpoint exists.
    if (error instanceof ApiError && [404, 405, 422].includes(error.status)) return "not_available";
    throw error;
  }
}
