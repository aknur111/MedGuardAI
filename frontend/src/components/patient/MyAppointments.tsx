"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { useNow } from "@/lib/doctorData";
import { cancelAppointment, localDate, localTime, myAppointments, specialtyText, type Appointment } from "@/lib/patientData";
import { dayMonth, weekday } from "@/lib/schedules";
import styles from "./Patient.module.css";
import { tr, useT } from "@/lib/i18n";

// Prototype page 15: the patient's appointments; a future one can be cancelled (FR-11).
export default function MyAppointments() {
  const t = useT();
  const [rows, setRows] = useState<Appointment[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asking, setAsking] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const now = useNow() ?? 0;

  useEffect(() => {
    let cancelled = false;
    myAppointments()
      .then((list) => !cancelled && setRows(list))
      .catch((caught) => !cancelled && setError(caught instanceof ApiError ? caught.message : tr("Не удалось загрузить записи")));
    return () => {
      cancelled = true;
    };
  }, []);

  const list = rows ?? [];
  const upcoming = list.filter((a) => a.status === "booked" && new Date(a.starts_at).getTime() > now);
  const past = list.filter((a) => !upcoming.includes(a)).reverse();

  async function cancel(id: number) {
    setBusy(true);
    setError(null);
    try {
      const row = await cancelAppointment(id);
      setRows((all) => (all ?? []).map((a) => (a.id === row.id ? row : a)));
      setAsking(null);
    } catch (caught) {
      setError(caught instanceof ApiError && caught.status === 409 ? t("Отменить можно только будущую запись.") : t("Не удалось отменить запись"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.headRow}>
        <div>
          <span className={styles.step}>{t("Личный кабинет")}</span>
          <h1 className={styles.title}>{t("Мои записи")}</h1>
        </div>
        <Link href="/patient/booking" className={styles.primary}>
          {t("Записаться к врачу")}
        </Link>
      </div>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      <section aria-labelledby="upcoming-title" className={styles.listSection}>
        <h2 id="upcoming-title" className={styles.labelTitle}>
          {t("Предстоящие")}
        </h2>
        {rows === null && !error && <p className={styles.muted}>{t("Загружаем…")}</p>}
        {rows !== null && upcoming.length === 0 && (
          <p className={styles.muted}>
            {t("Предстоящих записей нет.")} <Link href="/patient/booking">{t("Записаться к врачу")}</Link>
          </p>
        )}
        {upcoming.map((a) => {
          const date = localDate(a.starts_at);
          return (
            <article key={a.id} className={`${styles.card} ${styles.appointment}`}>
              <span className={styles.dateBadge}>
                <strong>{Number(date.slice(8, 10))}</strong>
                {dayMonth(date).split(" ")[1]}
              </span>
              <span className={styles.grow}>
                <strong>{a.doctor}</strong>
                <span className={styles.muted}>
                  {" "}
                  {specialtyText(a.specialty)} · {a.clinic}
                </span>
                <br />
                <strong>
                  {weekday(date)}, {localTime(a.starts_at)}
                </strong>{" "}
                <span className={`${styles.label} ${styles.l_doctor_confirmed}`}>{t("вы записаны")}</span>
              </span>
              {asking === a.id ? (
                <span className={styles.confirmCancel}>
                  {t("Отменить запись?")}
                  <button type="button" className={styles.danger} onClick={() => cancel(a.id)} disabled={busy}>
                    {t("Да, отменить")}
                  </button>
                  <button type="button" className={styles.ghost} onClick={() => setAsking(null)} disabled={busy}>
                    {t("Нет")}
                  </button>
                </span>
              ) : (
                <button type="button" className={styles.outlineDanger} onClick={() => setAsking(a.id)}>
                  {t("Отменить запись")}
                </button>
              )}
            </article>
          );
        })}
      </section>

      {past.length > 0 && (
        <section aria-labelledby="past-title" className={styles.listSection}>
          <h2 id="past-title" className={styles.labelTitle}>
            {t("Прошедшие и отменённые")}
          </h2>
          <ul className={`${styles.card} ${styles.pastList}`}>
            {past.map((a) => (
              <li key={a.id}>
                <span className={styles.muted}>{dayMonth(localDate(a.starts_at))} {localDate(a.starts_at).slice(0, 4)}</span>
                <span className={styles.grow}>
                  <strong>{a.doctor}</strong>
                  <span className={styles.muted}> {specialtyText(a.specialty)}</span>
                </span>
                <span className={`${styles.label} ${a.status === "cancelled" ? styles.l_cancelled : styles.l_visit_record}`}>
                  {a.status === "cancelled" ? t("отменена") : t("приём прошёл")}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
