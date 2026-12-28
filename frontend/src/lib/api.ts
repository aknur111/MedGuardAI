// A small client for the MedGuard API (backend/app/api). Only sign-in is wired
// for now; the screens of later tasks add their calls here.
//
// NEXT_PUBLIC_API_URL  where the API runs (default http://127.0.0.1:8000)
// NEXT_PUBLIC_USE_MOCKS  "true" (default) answers with fake data, "false" calls the API

import { MOCK_USERS } from "./mock";
import { mockDecideAlert, mockExplain, mockGetPrescription, mockPropose, mockSearchDrugs } from "./mockChecks";
import { mockApproveSchedule, mockCreateSchedule, mockEditTimes, mockGetSchedule } from "./mockSchedules";
import { mockAddVersion, mockCreateVisit, mockDecide, mockExtract, mockHistory, mockListPatients } from "./mockVisits";
import type { DoctorAppointment, HistoryItem, PatientListItem, PatientOut, PatientStatus } from "./patients";
import type { DecisionAction, DecisionOut, DrugOut, ExplanationOut, PrescriptionOut, ProposalIn } from "./prescriptions";
import { isRole, type Role } from "./roles";
import type { ScheduleIn, ScheduleOut } from "./schedules";
import { clearSession, readSession, replaceToken } from "./session";
import type { EntitiesOut, EntityIn, ExtractionOut, VisitOut } from "./visits";
import { tr } from "@/lib/i18n";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS !== "false";

// The backend refreshes the session token on each call (app/api/deps.py).
const SESSION_HEADER = "X-Session-Token";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export type TokenOut = { access_token: string; token_type: string; role: Role };
export type UserOut = { id: number; login: string; role: Role; patient_id: number | null };

type Options = { method?: "GET" | "POST"; body?: unknown; token?: string };

export async function request<T>(path: string, { method = "GET", body, token }: Options = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, tr("Сервер недоступен. Проверьте, что backend запущен."));
  }

  const refreshed = response.headers.get(SESSION_HEADER);
  if (refreshed) replaceToken(refreshed);

  if (!response.ok) {
    let detail = response.statusText;
    try {
      const data = (await response.json()) as { detail?: unknown };
      if (typeof data.detail === "string") detail = data.detail;
      // Some answers carry an object, e.g. {message, alert_ids} for a blocked approval.
      else if (data.detail && typeof (data.detail as { message?: unknown }).message === "string") {
        detail = (data.detail as { message: string }).message;
      }
    } catch {
      // The body was not JSON; keep the status text.
    }
    // An expired or revoked session: the role layout sends the user to sign in again.
    if (response.status === 401 && token) clearSession();
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

// The token of the signed-in user, for the calls of the screens.
function token(): string {
  const session = readSession();
  if (!session) throw new ApiError(401, tr("Войдите снова"));
  return session.token;
}

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export const api = {
  async login(login: string, password: string, mockRole: Role): Promise<TokenOut> {
    if (USE_MOCKS) {
      await wait(300);
      return { access_token: `mock-${mockRole}`, token_type: "bearer", role: mockRole };
    }
    const token = await request<TokenOut>("/auth/login", { method: "POST", body: { login, password } });
    if (!isRole(token.role)) throw new ApiError(500, tr("Неизвестная роль в ответе сервера"));
    return token;
  },

  async me(token: string): Promise<UserOut> {
    if (USE_MOCKS) {
      const role = token.replace("mock-", "") as Role;
      return { id: 1, login: MOCK_USERS[role]?.login ?? "user", role, patient_id: null };
    }
    return request<UserOut>("/auth/me", { token });
  },

  async logout(token: string): Promise<void> {
    if (USE_MOCKS) return;
    await request<void>("/auth/logout", { method: "POST", token });
  },

  // GET /patients (MED-41): the doctor's patients, search by name and status.
  async listPatients(q = "", status?: PatientStatus): Promise<{ total: number; items: PatientListItem[] }> {
    if (USE_MOCKS) return mockListPatients(q);
    const params = new URLSearchParams({ q, limit: "50" });
    if (status) params.set("status", status);
    return request(`/patients?${params}`, { token: token() });
  },

  async patient(patientId: number): Promise<PatientOut> {
    return request(`/patients/${patientId}`, { token: token() });
  },

  // GET /appointments (MED-47): the doctor's booked slots for a day or a week.
  async doctorAppointments(day: string, days = 1): Promise<DoctorAppointment[]> {
    return request(`/appointments?${new URLSearchParams({ day, days: String(days) })}`, { token: token() });
  },

  // GET /patients/{id}/history (MED-45): every entry with its source label.
  async patientHistory(patientId: number): Promise<HistoryItem[]> {
    if (USE_MOCKS) return mockHistory(patientId);
    return request(`/patients/${patientId}/history`, { token: token() });
  },

  // POST /patients/{id}/visits (MED-44): a new visit with its free-text note.
  async createVisit(patientId: number, note: string): Promise<VisitOut> {
    if (USE_MOCKS) return mockCreateVisit(patientId, note);
    return request(`/patients/${patientId}/visits`, { method: "POST", body: { note }, token: token() });
  },

  // POST /visits/{id}/versions: an edited note; earlier texts are kept.
  async addVersion(visitId: number, note: string): Promise<VisitOut> {
    if (USE_MOCKS) return mockAddVersion(visitId, note);
    return request(`/visits/${visitId}/versions`, { method: "POST", body: { note }, token: token() });
  },

  // POST /visits/{id}/extract (MED-34): suggestions from the local model, never applied.
  async extract(visitId: number): Promise<ExtractionOut> {
    if (USE_MOCKS) return mockExtract(visitId);
    return request(`/visits/${visitId}/extract`, { method: "POST", token: token() });
  },

  // POST /visits/{id}/entities: the doctor's decision on each suggestion (FR-18).
  async decideEntities(visitId: number, entities: EntityIn[]): Promise<EntitiesOut> {
    if (USE_MOCKS) {
      try {
        return await mockDecide(visitId, entities);
      } catch (error) {
        const status = (error as { status?: number }).status ?? 422;
        throw new ApiError(status, (error as Error).message);
      }
    }
    return request(`/visits/${visitId}/entities`, { method: "POST", body: { entities }, token: token() });
  },

  // GET /drugs (MED-36): medicines by brand, Russian generic or Latin name (FR-20).
  async searchDrugs(q: string): Promise<DrugOut[]> {
    if (USE_MOCKS) return mockSearchDrugs(q);
    return request(`/drugs?${new URLSearchParams({ q, limit: "8" })}`, { token: token() });
  },

  // POST /patients/{id}/prescriptions: stores the proposal and runs the safety check (FR-21).
  async propose(patientId: number, body: ProposalIn): Promise<PrescriptionOut> {
    if (USE_MOCKS) return withStatus(() => mockPropose(patientId, body));
    return request(`/patients/${patientId}/prescriptions`, { method: "POST", body, token: token() });
  },

  async prescription(id: number): Promise<PrescriptionOut> {
    if (USE_MOCKS) return withStatus(() => mockGetPrescription(id));
    return request(`/prescriptions/${id}`, { token: token() });
  },

  // POST /alerts/{id}/decision: accept the risk (with a comment, FR-29), change or cancel.
  async decideAlert(alertId: number, action: DecisionAction, comment: string | null): Promise<DecisionOut> {
    if (USE_MOCKS) return withStatus(() => mockDecideAlert(alertId, action, comment));
    return request(`/alerts/${alertId}/decision`, { method: "POST", body: { action, comment }, token: token() });
  },

  // POST /alerts/{id}/explanation (MED-33): a model-written explanation with sources.
  async explainAlert(alertId: number): Promise<ExplanationOut> {
    if (USE_MOCKS) return mockExplain(alertId);
    return request(`/alerts/${alertId}/explanation`, { method: "POST", token: token() });
  },

  // POST /patients/{id}/schedules (MED-39): a draft from the doctor's own prescriptions.
  async createSchedule(patientId: number, body: ScheduleIn): Promise<ScheduleOut> {
    if (USE_MOCKS) return withStatus(() => mockCreateSchedule(patientId, body));
    return request(`/patients/${patientId}/schedules`, { method: "POST", body, token: token() });
  },

  // POST /schedules/{id}/times: the doctor moves the intakes of one medicine.
  async editScheduleTimes(scheduleId: number, itemId: number, times: string[]): Promise<ScheduleOut> {
    if (USE_MOCKS) return withStatus(() => mockEditTimes(scheduleId, itemId, times));
    return request(`/schedules/${scheduleId}/times`, { method: "POST", body: { item_id: itemId, times }, token: token() });
  },

  // POST /schedules/{id}/approve: the final regimen is checked again, then shown to the patient.
  async approveSchedule(scheduleId: number): Promise<ScheduleOut> {
    if (USE_MOCKS) return withStatus(() => mockApproveSchedule(scheduleId));
    return request(`/schedules/${scheduleId}/approve`, { method: "POST", token: token() });
  },

  async schedule(scheduleId: number): Promise<ScheduleOut> {
    if (USE_MOCKS) return withStatus(() => mockGetSchedule(scheduleId));
    return request(`/schedules/${scheduleId}`, { token: token() });
  },
};

// Demo-mode errors carry a status like the API's.
async function withStatus<T>(call: () => Promise<T>): Promise<T> {
  try {
    return await call();
  } catch (error) {
    throw new ApiError((error as { status?: number }).status ?? 422, (error as Error).message);
  }
}
