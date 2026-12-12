// A small client for the MedGuard API (backend/app/api). Only sign-in is wired
// for now; the screens of later tasks add their calls here.
//
// NEXT_PUBLIC_API_URL  where the API runs (default http://127.0.0.1:8000)
// NEXT_PUBLIC_USE_MOCKS  "true" (default) answers with fake data, "false" calls the API

import { MOCK_USERS } from "./mock";
import { isRole, type Role } from "./roles";
import { replaceToken } from "./session";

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
    throw new ApiError(0, "Сервер недоступен. Проверьте, что backend запущен.");
  }

  const refreshed = response.headers.get(SESSION_HEADER);
  if (refreshed) replaceToken(refreshed);

  if (!response.ok) {
    let detail = response.statusText;
    try {
      const data = (await response.json()) as { detail?: unknown };
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      // The body was not JSON; keep the status text.
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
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
    if (!isRole(token.role)) throw new ApiError(500, "Неизвестная роль в ответе сервера");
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
};
