"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { api } from "@/lib/api";
import { MOCK_USERS } from "@/lib/mock";
import { ROLE_CONFIG, type Role } from "@/lib/roles";
import { clearSession, UNKNOWN, useSession } from "@/lib/session";
import { LogOutIcon, SearchIcon } from "./icons";
import Logo from "./Logo";
import styles from "./RoleShell.module.css";

function initials(name: string) {
  const parts = name.split(/\s+/).filter(Boolean);
  return (parts[0]?.[0] ?? "?").concat(parts[1]?.[0] ?? "").toUpperCase();
}

// The layout of one role: the header with its navigation, and the page below.
// Only a user of this role sees the page; anyone else is sent to the sign-in or
// the own home. The page is rendered on the server too but stays hidden until the
// browser has read the session, so no screen of another role flashes up.
export default function RoleShell({ role, children }: { role: Role; children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const state = useSession();
  const session = state === UNKNOWN ? null : state;
  const known = state !== UNKNOWN;
  const sessionRole = session?.role;
  const allowed = sessionRole === role;

  useEffect(() => {
    if (!known) return;
    if (!sessionRole) router.replace("/login");
    else if (sessionRole !== role) router.replace(ROLE_CONFIG[sessionRole].home);
  }, [known, sessionRole, role, router]);

  const config = ROLE_CONFIG[role];
  const subtitle = session?.token.startsWith("mock-") ? MOCK_USERS[role].title : config.label;

  async function signOut() {
    const token = session?.token;
    clearSession();
    if (token) await api.logout(token).catch(() => undefined);
    router.replace("/login");
  }

  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <Link href={config.home} aria-label="MedGuard, на главную">
          <Logo />
        </Link>

        <nav className={styles.nav} aria-label="Разделы">
          {config.nav.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`${styles.navLink} ${active ? styles.navActive : ""}`}
                aria-current={active ? "page" : undefined}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className={styles.right}>
          {role === "doctor" && (
            <label className={styles.search}>
              <SearchIcon size={18} />
              <span className="visually-hidden">Поиск</span>
              <input placeholder="Найти пациента или препарат" disabled title="Поиск появится в следующих задачах" />
            </label>
          )}
          {allowed && session && (
            <div className={styles.user}>
              <span className={styles.avatar}>{initials(session.displayName)}</span>
              <span className={styles.userText}>
                <span className={styles.userName}>{session.displayName}</span>
                <span className={styles.userRole}>{subtitle}</span>
              </span>
              <button type="button" className={styles.logout} onClick={signOut} aria-label="Выйти">
                <LogOutIcon size={18} />
              </button>
            </div>
          )}
        </div>
      </header>

      <main className={styles.main} hidden={!allowed} aria-busy={!allowed}>
        {children}
      </main>
    </div>
  );
}
