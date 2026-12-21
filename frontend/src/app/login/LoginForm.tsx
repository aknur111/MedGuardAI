"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ArrowRightIcon, CheckIcon, EyeIcon, ShieldCheckIcon, StethoscopeIcon, UserIcon } from "@/components/icons";
import { api, ApiError, USE_MOCKS } from "@/lib/api";
import { MOCK_USERS } from "@/lib/mock";
import { ROLE_CONFIG, ROLES, type Role } from "@/lib/roles";
import { readSession, saveSession } from "@/lib/session";
import styles from "./login.module.css";

const ROLE_ICONS: Record<Role, React.ReactNode> = {
  doctor: <StethoscopeIcon size={22} />,
  patient: <UserIcon size={22} />,
  administrator: <ShieldCheckIcon size={22} />,
};

export default function LoginForm() {
  const router = useRouter();
  const [role, setRole] = useState<Role>("doctor");
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hint, setHint] = useState(false);
  const [busy, setBusy] = useState(false);

  // A user who is already signed in goes straight to the own screens.
  useEffect(() => {
    const session = readSession();
    if (session) router.replace(ROLE_CONFIG[session.role].home);
  }, [router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!login.trim() || !password) {
      setError("Введите логин и пароль");
      return;
    }
    setBusy(true);
    try {
      const token = await api.login(login.trim(), password, role);
      if (token.role !== role) {
        // The account exists but belongs to another role: do not keep its session.
        await api.logout(token.access_token).catch(() => undefined);
        setError(`Этот аккаунт не относится к роли «${ROLE_CONFIG[role].label}». Выберите свою роль.`);
        return;
      }
      const displayName = USE_MOCKS ? MOCK_USERS[role].displayName : login.trim();
      const session = { token: token.access_token, role, login: login.trim(), displayName };
      saveSession(session, remember);
      if (role === "patient" && !USE_MOCKS) {
        // The patient's own record: its id for the patient's screens and the name.
        const me = await api.me(token.access_token);
        if (me.patient_id) {
          const patient = await api.patient(me.patient_id).catch(() => null);
          saveSession({ ...session, patientId: me.patient_id, displayName: patient?.full_name ?? displayName }, remember);
        }
      }
      router.replace(ROLE_CONFIG[role].home);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        setError("Неверный логин или пароль, либо аккаунт временно заблокирован");
      } else if (caught instanceof ApiError) {
        setError(caught.message);
      } else {
        setError("Не удалось войти. Попробуйте ещё раз.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={styles.card} onSubmit={handleSubmit} noValidate>
      <h2 className={styles.title}>Добро пожаловать</h2>

      <fieldset className={styles.roles}>
        <legend className="visually-hidden">Роль</legend>
        {ROLES.map((item) => (
          <label key={item} className={`${styles.role} ${role === item ? styles.roleActive : ""}`}>
            <input
              type="radio"
              name="role"
              value={item}
              checked={role === item}
              onChange={() => setRole(item)}
              className="visually-hidden"
            />
            {role === item && (
              <span className={styles.roleCheck} aria-hidden="true">
                <CheckIcon size={11} />
              </span>
            )}
            <span className={styles.roleIcon}>{ROLE_ICONS[item]}</span>
            <span className={styles.roleLabel}>{ROLE_CONFIG[item].label}</span>
          </label>
        ))}
      </fieldset>

      <label className={styles.fieldLabel} htmlFor="login">
        Логин или ИИН
      </label>
      <input
        id="login"
        name="login"
        className={styles.input}
        placeholder={`например, ${MOCK_USERS.doctor.login}`}
        autoComplete="username"
        value={login}
        onChange={(event) => setLogin(event.target.value)}
      />

      <label className={styles.fieldLabel} htmlFor="password">
        Пароль
      </label>
      <div className={styles.passwordWrap}>
        <input
          id="password"
          name="password"
          type={showPassword ? "text" : "password"}
          className={styles.input}
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <button
          type="button"
          className={styles.eye}
          onClick={() => setShowPassword((value) => !value)}
          aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"}
        >
          <EyeIcon size={20} off={showPassword} />
        </button>
      </div>

      <div className={styles.row}>
        <label className={styles.remember}>
          <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} />
          Запомнить меня
        </label>
        <button type="button" className={styles.forgot} onClick={() => setHint((value) => !value)}>
          Забыли пароль?
        </button>
      </div>
      {hint && <p className={styles.hint}>Новый пароль выдаёт администратор вашей клиники.</p>}

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      <button type="submit" className={styles.submit} disabled={busy}>
        {busy ? "Входим…" : "Войти"}
        {!busy && <ArrowRightIcon size={18} />}
      </button>

      <p className={styles.registerNote}>
        Впервые здесь? <Link href="/register">Создать профиль пациента</Link>
      </p>
      {USE_MOCKS && <p className={styles.mockNote}>Демо-режим: подойдут любой логин и пароль.</p>}
    </form>
  );
}
