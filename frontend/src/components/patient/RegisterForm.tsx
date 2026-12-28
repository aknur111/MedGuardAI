"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import LangSwitch from "@/components/LangSwitch";
import Logo from "@/components/Logo";
import { ApiError } from "@/lib/api";
import { useToday } from "@/lib/doctorData";
import { normalisePhone, register, registerErrors, type RegisterIn, type Sex } from "@/lib/patientData";
import { saveSession } from "@/lib/session";
import styles from "./Patient.module.css";
import { useT } from "@/lib/i18n";

const EMPTY = { full_name: "", birth_date: "", sex: "f" as Sex, phone: "", login: "", password: "", consent: false };

// FR-04: one short form (the acceptance asks for at most 3 minutes); the history is the
// next step, on its own screen.
export default function RegisterForm() {
  const t = useT();
  const router = useRouter();
  const today = useToday() ?? "2100-01-01";
  const [form, setForm] = useState(EMPTY);
  const [shown, setShown] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const errors = registerErrors(form, today);
  const set = (key: keyof typeof EMPTY) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: key === "consent" ? event.target.checked : event.target.value });

  async function submit(event: FormEvent) {
    event.preventDefault();
    setShown(true);
    setError(null);
    if (Object.keys(errors).length) return;
    const body: RegisterIn = {
      login: form.login.trim(),
      password: form.password,
      full_name: form.full_name.trim(),
      birth_date: form.birth_date,
      sex: form.sex,
      phone: normalisePhone(form.phone)!,
    };
    setBusy(true);
    try {
      const out = await register(body);
      saveSession(
        { token: out.access_token, role: "patient", login: body.login, displayName: body.full_name, patientId: out.patient_id },
        false,
      );
      router.replace("/patient/history");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) setError(t("Аккаунт с таким логином или телефоном уже есть. Войдите или укажите другие."));
      else if (caught instanceof ApiError) setError(caught.message);
      else setError(t("Не удалось создать профиль. Попробуйте ещё раз."));
    } finally {
      setBusy(false);
    }
  }

  const field = (key: keyof typeof errors) =>
    shown && errors[key] ? (
      <span id={`reg-${key}-error`} className={styles.fieldError}>
        {errors[key]}
      </span>
    ) : null;

  return (
    <div className={styles.registerPage}>
      <header className={styles.registerTop}>
        <Logo />
        <span className={styles.registerTopRight}>
          <span>
            {t("Уже есть аккаунт?")} <Link href="/login">{t("Войти")}</Link>
          </span>
          <LangSwitch />
        </span>
      </header>

      <div className={styles.registerColumns}>
        <form className={styles.card} onSubmit={submit} noValidate aria-labelledby="register-title">
          <span className={styles.step}>{t("Шаг 1 из 2")}</span>
          <h1 id="register-title" className={styles.title}>
            {t("Создайте профиль")}
          </h1>
          <p className={styles.muted}>{t("Расскажите немного о себе. Это займёт пару минут и нужно один раз.")}</p>

          <div className={styles.field}>
            <label htmlFor="reg-full_name">{t("ФИО")}</label>
            <input id="reg-full_name" aria-invalid={shown && !!errors.full_name} aria-describedby={shown && errors.full_name ? "reg-full_name-error" : undefined} value={form.full_name} onChange={set("full_name")} autoComplete="name" placeholder={t("Фамилия Имя Отчество")} />
            {field("full_name")}
          </div>

          <div className={styles.row}>
            <div className={styles.field}>
            <label htmlFor="reg-birth_date">{t("Дата рождения")}</label>
            <input id="reg-birth_date" aria-invalid={shown && !!errors.birth_date} aria-describedby={shown && errors.birth_date ? "reg-birth_date-error" : undefined} type="date" value={form.birth_date} onChange={set("birth_date")} max={today} autoComplete="bday" />
            {field("birth_date")}
          </div>
            <fieldset className={styles.sex}>
              <legend>{t("Пол")}</legend>
              {(["f", "m"] as Sex[]).map((value) => (
                <label key={value} className={form.sex === value ? styles.sexActive : ""}>
                  <input type="radio" name="sex" className="visually-hidden" checked={form.sex === value} onChange={() => setForm({ ...form, sex: value })} />
                  {value === "f" ? t("Женский") : t("Мужской")}
                </label>
              ))}
            </fieldset>
          </div>

          <div className={styles.field}>
            <label htmlFor="reg-phone">{t("Телефон")}</label>
            <input id="reg-phone" aria-invalid={shown && !!errors.phone} aria-describedby={shown && errors.phone ? "reg-phone-error" : undefined} type="tel" value={form.phone} onChange={set("phone")} autoComplete="tel" placeholder="+7 701 555 12 34" />
            {field("phone")}
          </div>

          <div className={styles.row}>
            <div className={styles.field}>
            <label htmlFor="reg-login">{t("Логин")}</label>
            <input id="reg-login" aria-invalid={shown && !!errors.login} aria-describedby={shown && errors.login ? "reg-login-error" : undefined} value={form.login} onChange={set("login")} autoComplete="username" placeholder={t("например, a.tleubaeva")} />
            {field("login")}
          </div>
            <div className={styles.field}>
            <label htmlFor="reg-password">{t("Пароль")}</label>
            <input id="reg-password" aria-invalid={shown && !!errors.password} aria-describedby={shown && errors.password ? "reg-password-error" : undefined} type="password" value={form.password} onChange={set("password")} autoComplete="new-password" placeholder={t("не короче 8 знаков")} />
            {field("password")}
          </div>
          </div>

          <label className={styles.consent}>
            <input type="checkbox" checked={form.consent} onChange={set("consent")} />
            {t("Я согласен(на), чтобы врач клиники видел мои данные при записи к нему.")}
          </label>
          {field("consent")}

          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}

          <div className={styles.formFoot}>
            <button type="submit" className={styles.primary} disabled={busy}>
              {busy ? t("Создаём…") : t("Продолжить")}
            </button>
          </div>
        </form>

        <aside className={styles.card} aria-label={t("Как это работает")}>
          <h2 className={styles.cardTitle}>{t("Как это работает")}</h2>
          <ol className={styles.steps}>
            <li className={styles.stepActive}>{t("Профиль")}</li>
            <li>{t("Моя история: болезни, аллергии, лекарства")}</li>
            <li>{t("Запись к врачу")}</li>
          </ol>
          <h3 className={styles.smallTitle}>{t("Зачем профиль")}</h3>
          <ul className={styles.why}>
            <li>{t("Врач увидит вашу историю на приёме и не будет спрашивать всё заново.")}</li>
            <li>{t("Без профиля запись к врачу недоступна.")}</li>
            <li>{t("Вы сами решаете, что записать. Врач потом подтверждает данные.")}</li>
          </ul>
          <p className={styles.note}>{t("Ваши данные видят только вы и врачи клиники, куда вы записались. Администратор приложения их не видит.")}</p>
        </aside>
      </div>
    </div>
  );
}
