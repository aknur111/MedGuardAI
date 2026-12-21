"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Avatar from "@/components/Avatar";
import { ApiError } from "@/lib/api";
import { book, freeSlots, localDate, localTime, specialtyText, type Appointment, type FreeSlot } from "@/lib/patientData";
import { addDays, dayMonth, weekday } from "@/lib/schedules";
import styles from "./Patient.module.css";

function bookingMessage(error: unknown) {
  if (error instanceof ApiError) {
    if (/already booked|not available/.test(error.message)) return "Это время только что заняли. Выберите другое.";
    if (/at this time|same time/.test(error.message)) return "У вас уже есть запись на это время.";
    if (/profile/.test(error.message)) return "Сначала создайте профиль пациента.";
    return error.message;
  }
  return "Не удалось записаться. Попробуйте ещё раз.";
}

// Prototype page 14: free time of the doctors (FR-10) and booking (FR-11).
export default function Booking() {
  const [slots, setSlots] = useState<FreeSlot[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [clinic, setClinic] = useState<number | "all">("all");
  const [specialty, setSpecialty] = useState<string>("all");
  const [day, setDay] = useState<string | null>(null);
  const [chosen, setChosen] = useState<FreeSlot | null>(null);
  const [busy, setBusy] = useState(false);
  const [booked, setBooked] = useState<Appointment | null>(null);

  const [first, setFirst] = useState<string | null>(null);
  const [daySlots, setDaySlots] = useState<Record<string, FreeSlot[]>>({});

  async function load(date?: string) {
    try {
      const rows = await freeSlots(date);
      if (date) setDaySlots((all) => ({ ...all, [date]: rows }));
      else setSlots(rows);
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Не удалось загрузить свободное время");
    }
  }

  // The first answer tells the nearest free day; every day is then asked for on its own.
  useEffect(() => {
    let cancelled = false;
    freeSlots()
      .then((rows) => {
        if (cancelled) return;
        setSlots(rows);
        setFirst(rows.length ? localDate(rows[0].starts_at) : null);
      })
      .catch((caught) => !cancelled && setError(caught instanceof ApiError ? caught.message : "Не удалось загрузить свободное время"));
    return () => {
      cancelled = true;
    };
  }, []);

  const calendar = first
    ? Array.from({ length: 21 }, (_, i) => addDays(first, i)).filter((date) => !["сб", "вс"].includes(weekday(date))).slice(0, 10)
    : [];

  useEffect(() => {
    const date = day ?? first;
    if (!date || daySlots[date]) return;
    let cancelled = false;
    freeSlots(date)
      .then((rows) => !cancelled && setDaySlots((all) => ({ ...all, [date]: rows })))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [day, first, daySlots]);

  const all = [...(slots ?? []), ...Object.values(daySlots).flat()].filter((s, i, list) => list.findIndex((o) => o.id === s.id) === i);
  const clinics = [...new Map(all.map((s) => [s.clinic_id, s.clinic])).entries()];
  const specialties = [...new Set(all.map((s) => s.specialty))];
  const filtered = all.filter((s) => (clinic === "all" || s.clinic_id === clinic) && (specialty === "all" || s.specialty === specialty));
  const days = calendar.length ? calendar : [...new Set(filtered.map((s) => localDate(s.starts_at)))].sort().slice(0, 10);
  const shownDay = day && days.includes(day) ? day : days[0] ?? null;
  const ofDay = filtered.filter((s) => localDate(s.starts_at) === shownDay);
  const doctors = [...new Map(ofDay.map((s) => [s.doctor_id, s])).values()];

  async function confirm() {
    if (!chosen) return;
    setBusy(true);
    setError(null);
    try {
      setBooked(await book(chosen.id));
    } catch (caught) {
      setError(bookingMessage(caught));
      setChosen(null);
      await load(shownDay ?? undefined);
    } finally {
      setBusy(false);
    }
  }

  if (booked) {
    return (
      <section className={`${styles.card} ${styles.narrow}`} aria-labelledby="booked-title">
        <h1 id="booked-title" className={styles.title}>
          Вы записаны
        </h1>
        <p>
          <strong>{booked.doctor}</strong>, {specialtyText(booked.specialty).toLowerCase()} · {booked.clinic}
          <br />
          {dayMonth(localDate(booked.starts_at))}, {weekday(localDate(booked.starts_at))}, {localTime(booked.starts_at)}
        </p>
        <p className={styles.muted}>Врач клиники увидит вашу историю. Отменить запись можно в «Мои записи» до начала приёма.</p>
        <div className={styles.formFoot}>
          <Link href="/patient" className={styles.primary}>
            Мои записи
          </Link>
          <button type="button" className={styles.ghost} onClick={() => {
              setBooked(null);
              setChosen(null);
              setDaySlots({});
              load();
            }}>
            Записаться ещё
          </button>
        </div>
      </section>
    );
  }

  return (
    <div className={styles.page}>
      <div>
        <span className={styles.step}>Запись к врачу</span>
        <h1 className={styles.title}>Записаться на приём</h1>
      </div>

      <div className={styles.bookingLayout}>
        <aside className={styles.card} aria-label="Фильтры">
          <span className={styles.labelTitle}>Клиника</span>
          <div className={styles.filterList}>
            <button type="button" className={clinic === "all" ? styles.filterActive : styles.filter} onClick={() => setClinic("all")} aria-pressed={clinic === "all"}>
              Все клиники
            </button>
            {clinics.map(([id, name]) => (
              <button key={id} type="button" className={clinic === id ? styles.filterActive : styles.filter} onClick={() => setClinic(id)} aria-pressed={clinic === id}>
                {name}
              </button>
            ))}
          </div>
          <span className={styles.labelTitle}>Специальность</span>
          <div className={styles.chips}>
            {["all", ...specialties].map((value) => (
              <button key={value} type="button" className={specialty === value ? styles.chipActive : styles.chip} onClick={() => setSpecialty(value)} aria-pressed={specialty === value}>
                {value === "all" ? "Все" : specialtyText(value)}
              </button>
            ))}
          </div>
          <p className={styles.note}>Врачи сами выставляют свободное время. Здесь только то, что ещё не занято.</p>
        </aside>

        <div className={styles.slotsColumn}>
          <div className={`${styles.card} ${styles.dayStrip}`} role="group" aria-label="День">
            {days.map((date) => (
              <button key={date} type="button" className={date === shownDay ? styles.dayActive : styles.dayButton} onClick={() => { setDay(date); setChosen(null); }} aria-pressed={date === shownDay}>
                <span>{weekday(date)}</span>
                <strong>{Number(date.slice(8, 10))}</strong>
                <span>{dayMonth(date).split(" ")[1].slice(0, 3)}</span>
              </button>
            ))}
            {slots !== null && days.length === 0 && <p className={styles.muted}>Свободного времени нет.</p>}
          </div>

          <section className={styles.card} aria-label="Врачи и время">
            {slots === null && !error && <p className={styles.muted}>Загружаем свободное время…</p>}
            {slots !== null && shownDay && daySlots[shownDay] && doctors.length === 0 && (
              <p className={styles.muted}>В этот день свободного времени нет. Выберите другой день, клинику или специальность.</p>
            )}
            {doctors.map((doctor) => (
              <div key={doctor.doctor_id} className={styles.doctor}>
                <div className={styles.doctorHead}>
                  <Avatar name={doctor.doctor} />
                  <span>
                    <strong>{doctor.doctor}</strong>
                    <span className={styles.muted}>
                      {" "}
                      {specialtyText(doctor.specialty)} · {doctor.clinic}
                    </span>
                  </span>
                </div>
                <div className={styles.times}>
                  {ofDay
                    .filter((s) => s.doctor_id === doctor.doctor_id)
                    .map((slot) => (
                      <button
                        key={slot.id}
                        type="button"
                        className={chosen?.id === slot.id ? styles.timeActive : styles.time}
                        onClick={() => setChosen(slot)}
                        aria-pressed={chosen?.id === slot.id}
                        aria-label={`${doctor.doctor}, ${localTime(slot.starts_at)}`}
                      >
                        {localTime(slot.starts_at)}
                      </button>
                    ))}
                </div>
              </div>
            ))}
          </section>
        </div>

        <aside className={styles.card} aria-label="Ваша запись">
          <h2 className={styles.cardTitle}>Ваша запись</h2>
          {chosen ? (
            <>
              <div className={styles.doctorHead}>
                <Avatar name={chosen.doctor} />
                <span>
                  <strong>{chosen.doctor}</strong>
                  <span className={styles.muted}> {specialtyText(chosen.specialty)}</span>
                </span>
              </div>
              <span className={styles.labelTitle}>Когда</span>
              <strong>
                {dayMonth(localDate(chosen.starts_at))}, {weekday(localDate(chosen.starts_at))}, {localTime(chosen.starts_at)}
              </strong>
              <span className={styles.labelTitle}>Где</span>
              <span>{chosen.clinic}</span>
            </>
          ) : (
            <p className={styles.muted}>Выберите время у врача.</p>
          )}
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
          <button type="button" className={`${styles.primary} ${styles.wide}`} onClick={confirm} disabled={!chosen || busy}>
            {busy ? "Записываем…" : "Записаться"}
          </button>
        </aside>
      </div>
    </div>
  );
}
