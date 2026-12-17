"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { useNow } from "@/lib/doctorData";
import { cancelAppointment, localDate, localTime, myAppointments, specialtyText, type Appointment } from "@/lib/patientData";
import { dayMonth, weekday } from "@/lib/schedules";
import styles from "./Patient.module.css";

// Prototype page 15: the patient's appointments; a future one can be cancelled (FR-11).
export default function MyAppointments() {
  const [rows, setRows] = useState<Appointment[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asking, setAsking] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const now = useNow() ?? 0;

  useEffect(() => {
    let cancelled = false;
    myAppointments()
      .then((list) => !cancelled && setRows(list))
      .catch((caught) => !cancelled && setError(caught instanceof ApiError ? caught.message : "Не удалось загрузить записи"));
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
      setError(caught instanceof ApiError && caught.status === 409 ? "Отменить можно только будущую запись." : "Не удалось отменить запись");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.headRow}>
        <div>
          <span className={styles.step}>Личный кабинет</span>
          <h1 className={styles.title}>Мои записи</h1>
        </div>
        <Link href="/patient/booking" className={styles.primary}>
          Записаться к врачу
        </Link>
      </div>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      <section aria-labelledby="upcoming-title" className={styles.listSection}>
        <h2 id="upcoming-title" className={styles.labelTitle}>
          Предстоящие
        </h2>
        {rows === null && !error && <p className={styles.muted}>Загружаем…</p>}
        {rows !== null && upcoming.length === 0 && (
          <p className={styles.muted}>
            Предстоящих записей нет. <Link href="/patient/booking">Записаться к врачу</Link>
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
                <span className={`${styles.label} ${styles.l_doctor_confirmed}`}>вы записаны</span>
              </span>
              {asking === a.id ? (
                <span className={styles.confirmCancel}>
                  Отменить запись?
                  <button type="button" className={styles.danger} onClick={() => cancel(a.id)} disabled={busy}>
                    Да, отменить
                  </button>
                  <button type="button" className={styles.ghost} onClick={() => setAsking(null)} disabled={busy}>
                    Нет
                  </button>
                </span>
              ) : (
                <button type="button" className={styles.outlineDanger} onClick={() => setAsking(a.id)}>
                  Отменить запись
                </button>
              )}
            </article>
          );
        })}
      </section>

      {past.length > 0 && (
        <section aria-labelledby="past-title" className={styles.listSection}>
          <h2 id="past-title" className={styles.labelTitle}>
            Прошедшие и отменённые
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
                  {a.status === "cancelled" ? "отменена" : "приём прошёл"}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
