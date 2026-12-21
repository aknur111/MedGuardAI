"use client";

import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { clinicsWithDoctors, setActivation, statistics, type ClinicDoctors, type StatisticsOut } from "@/lib/adminData";
import { specialtyText } from "@/lib/patientData";
import styles from "./Admin.module.css";

function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0] ?? "")
    .join("")
    .toUpperCase();
}

function message(caught: unknown, fallback: string): string {
  return caught instanceof ApiError ? caught.message : fallback;
}

// Prototype page 20: counts per clinic (FR-39), the doctors of a clinic (FR-40) and
// the switch that turns a doctor account on or off (FR-44). Only counts and the
// doctors' own work fields are shown: no patient, appointment or clinical data.
export default function AdminOverview() {
  const [stats, setStats] = useState<StatisticsOut | null>(null);
  const [clinics, setClinics] = useState<ClinicDoctors[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [asking, setAsking] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([statistics(), clinicsWithDoctors()])
      .then(([s, c]) => {
        if (cancelled) return;
        setStats(s);
        setClinics(c);
        setSelected((current) => current ?? c[0]?.clinic_id ?? null);
      })
      .catch((caught) => !cancelled && setError(message(caught, "Не удалось загрузить обзор")));
    return () => {
      cancelled = true;
    };
  }, []);

  async function toggle(doctorId: number, active: boolean) {
    setBusy(doctorId);
    setError(null);
    try {
      const account = await setActivation(doctorId, active);
      setClinics((all) =>
        (all ?? []).map((c) => ({
          ...c,
          doctors: c.doctors.map((d) => (d.doctor_id === account.doctor_id ? account : d)),
        })),
      );
      setStats(await statistics());
      setAsking(null);
    } catch (caught) {
      setError(message(caught, "Не удалось изменить доступ"));
    } finally {
      setBusy(null);
    }
  }

  const rows = stats?.clinics ?? [];
  const total = (key: "doctors" | "active_users" | "signed_in_30_days") => rows.reduce((sum, c) => sum + c[key], 0);
  const clinic = clinics?.find((c) => c.clinic_id === selected) ?? null;
  const activeCount = clinic?.doctors.filter((d) => d.active).length ?? 0;

  const tiles = [
    { value: stats?.clinics_total, label: "клиник пользуются MedGuard", tone: styles.tileRed, icon: "▣" },
    { value: stats && total("doctors"), label: "врачей в клиниках", tone: styles.tileBlue, icon: "◯" },
    { value: stats && total("active_users"), label: "активных учётных записей", tone: styles.tileTeal, icon: "∿" },
    { value: stats && total("signed_in_30_days"), label: "входили за 30 дней", tone: styles.tileAmber, icon: "→" },
  ];

  return (
    <div className={styles.page}>
      <div>
        <span className={styles.kicker}>Роль: администратор</span>
        <h1 className={styles.title}>Обзор использования</h1>
      </div>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      <div className={styles.tiles} aria-label="Счётчики">
        {tiles.map((tile) => (
          <div key={tile.label} className={styles.tile}>
            <span className={`${styles.tileIcon} ${tile.tone}`} aria-hidden>
              {tile.icon}
            </span>
            <div>
              <div className={styles.tileValue}>{tile.value ?? "…"}</div>
              <div className={styles.tileLabel}>{tile.label}</div>
            </div>
          </div>
        ))}
      </div>

      <div className={styles.split}>
        <section className={styles.card} aria-label="Клиники">
          <div className={styles.cardHead}>
            <h2 className={styles.cardTitle}>Клиники</h2>
            <span className={styles.muted}>входили за 30 дней</span>
          </div>
          {stats === null && !error && <p className={styles.muted}>Загружаем…</p>}
          <ul className={styles.clinicList}>
            {rows.map((c) => {
              const share = c.active_users ? Math.round((c.signed_in_30_days / c.active_users) * 100) : 0;
              return (
                <li key={c.clinic_id}>
                  <button
                    type="button"
                    className={`${styles.clinic} ${c.clinic_id === selected ? styles.clinicSelected : ""}`}
                    aria-pressed={c.clinic_id === selected}
                    onClick={() => {
                      setSelected(c.clinic_id);
                      setAsking(null);
                    }}
                  >
                    <span className={styles.clinicText}>
                      <strong>{c.name}</strong>
                      <span className={styles.muted}>
                        {c.city} · {c.doctors} {doctorsWord(c.doctors)}
                      </span>
                    </span>
                    <span className={styles.clinicBar}>
                      <span className={styles.clinicCount}>
                        {c.signed_in_30_days} из {c.active_users}
                      </span>
                      <span className={styles.bar}>
                        <span className={styles.barFill} style={{ width: `${share}%` }} />
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          <p className={styles.footnote}>
            Показаны только счётчики. Данные пациентов, записи и назначения администратору недоступны.
          </p>
        </section>

        <section className={styles.card} aria-label={clinic ? `Врачи: ${clinic.name}` : "Врачи"}>
          <div className={styles.cardHead}>
            <h2 className={styles.cardTitle}>{clinic ? `Врачи: ${clinic.name}` : "Врачи"}</h2>
            {clinic && (
              <span className={styles.badge}>
                {clinic.doctors.length} {doctorsWord(clinic.doctors.length)}, активны {activeCount}
              </span>
            )}
          </div>
          {clinic && clinic.doctors.length === 0 && <p className={styles.muted}>В этой клинике пока нет врачей.</p>}
          {clinic && clinic.doctors.length > 0 && (
            <table className={styles.table}>
              <thead>
                <tr>
                  <th aria-label="Инициалы" />
                  <th>Врач</th>
                  <th>Специальность</th>
                  <th>Доступ</th>
                </tr>
              </thead>
              <tbody>
                {clinic.doctors.map((d) => (
                  <tr key={d.doctor_id} className={d.active ? "" : styles.off}>
                    <td>
                      <span className={styles.avatar} aria-hidden>
                        {initials(d.name)}
                      </span>
                    </td>
                    <td className={styles.strong}>{d.name}</td>
                    <td>{specialtyText(d.specialty)}</td>
                    <td>
                      {asking === d.doctor_id ? (
                        <span className={styles.confirm}>
                          <span>Отключить вход?</span>
                          <button
                            type="button"
                            className={styles.dangerButton}
                            disabled={busy !== null}
                            onClick={() => toggle(d.doctor_id, false)}
                          >
                            Отключить
                          </button>
                          <button type="button" className={styles.ghostButton} onClick={() => setAsking(null)}>
                            Нет
                          </button>
                        </span>
                      ) : (
                        <button
                          type="button"
                          role="switch"
                          aria-checked={d.active}
                          aria-label={`Доступ: ${d.name}`}
                          className={`${styles.switch} ${d.active ? styles.switchOn : ""}`}
                          disabled={busy !== null}
                          onClick={() => (d.active ? setAsking(d.doctor_id) : toggle(d.doctor_id, true))}
                        >
                          <span className={styles.knob} />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className={styles.note}>
            Отключённый врач не может войти, его открытые сессии заканчиваются, прошлые записи не меняются.
            Администратор не видит пациентов этого врача.
          </p>
        </section>
      </div>
    </div>
  );
}

function doctorsWord(n: number): string {
  const tens = n % 100;
  const ones = n % 10;
  if (tens >= 11 && tens <= 14) return "врачей";
  if (ones === 1) return "врач";
  if (ones >= 2 && ones <= 4) return "врача";
  return "врачей";
}
