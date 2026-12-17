// The signed-in session lives in the browser only. "Remember me" keeps it in
// localStorage; otherwise it lives in sessionStorage and ends with the tab.

import { useSyncExternalStore } from "react";
import { isRole, type Role } from "./roles";

export type Session = {
  token: string;
  role: Role;
  login: string;
  displayName: string;
  // The patient's own record, for a patient account.
  patientId?: number;
};

const KEY = "medguard.session";
// Sent when this tab changes the session; the "storage" event covers other tabs.
const CHANGE_EVENT = "medguard:session";

function stores(): Storage[] {
  try {
    return [window.sessionStorage, window.localStorage];
  } catch {
    // Storage can be switched off in the browser settings.
    return [];
  }
}

// The stored text of the session; a string, so that React compares it by value.
function snapshot(): string | null {
  for (const store of stores()) {
    try {
      const raw = store.getItem(KEY);
      if (raw) return raw;
    } catch {
      // Unreadable storage counts as no session.
    }
  }
  return null;
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

function notify() {
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function parse(raw: string | null): Session | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as Partial<Session>;
    if (typeof value.token === "string" && isRole(value.role)) {
      return {
        token: value.token,
        role: value.role,
        login: String(value.login ?? ""),
        displayName: String(value.displayName ?? value.login ?? ""),
        patientId: typeof value.patientId === "number" ? value.patientId : undefined,
      };
    }
  } catch {
    // A broken entry counts as no session.
  }
  return null;
}

export function readSession(): Session | null {
  return parse(snapshot());
}

export const UNKNOWN = "unknown";

// The session for rendering: "unknown" on the server and during hydration, when
// browser storage cannot be read yet; afterwards the session or null.
export function useSession(): Session | null | typeof UNKNOWN {
  const raw = useSyncExternalStore(subscribe, snapshot, () => UNKNOWN);
  return raw === UNKNOWN ? UNKNOWN : parse(raw);
}

export function saveSession(session: Session, remember: boolean): void {
  const [temporary, lasting] = stores();
  for (const store of stores()) {
    try {
      store.removeItem(KEY);
    } catch {
      // Nothing to remove.
    }
  }
  try {
    (remember ? lasting : temporary)?.setItem(KEY, JSON.stringify(session));
  } catch {
    // Without storage the session ends with the page.
  }
  notify();
}

// The backend sends a refreshed token in X-Session-Token; keep it where the old one was.
export function replaceToken(token: string): void {
  for (const store of stores()) {
    try {
      const raw = store.getItem(KEY);
      if (raw) store.setItem(KEY, JSON.stringify({ ...JSON.parse(raw), token }));
    } catch {
      // Ignore: the next request asks for a new sign-in if the token expired.
    }
  }
  // No notify: the role and the name stay the same, so nothing on screen changes.
}

export function clearSession(): void {
  for (const store of stores()) {
    try {
      store.removeItem(KEY);
    } catch {
      // Nothing to clear.
    }
  }
  notify();
}
