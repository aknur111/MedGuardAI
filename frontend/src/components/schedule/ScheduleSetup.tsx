"use client";

import Link from "next/link";
import { useState } from "react";
import { formatTime, mealOf, MEAL_LABEL, MEALS, presetTimes, type Meal } from "@/lib/scheduleRules";
import { outcomeOf, regimenLine, type Checked } from "@/lib/prescriptions";
import styles from "./Schedule.module.css";
import { useT } from "@/lib/i18n";

function capital(text: string) {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

// Choose the medicines, the meal relation of each and the first day; the backend
// then generates the times (POST /patients/{id}/schedules).
export default function ScheduleSetup({
  patientName,
  checks,
  today,
  busy,
  error,
  onCreate,
}: {
  patientName: string;
  checks: Checked[];
  today: string;
  busy: boolean;
  error: string | null;
  onCreate: (ids: number[], relations: Record<number, Meal>, start: string) => void;
}) {
  const t = useT();
  const usable = checks.filter((check) => outcomeOf(check) !== "cancelled");
  const [chosen, setChosen] = useState<number[]>(usable.map((check) => check.id));
  const [meals, setMeals] = useState<Record<number, Meal>>(
    Object.fromEntries(usable.map((check) => [check.id, mealOf(check.intake_condition) ?? "any"])),
  );
  const [start, setStart] = useState(today);

  if (usable.length === 0) {
    return (
      <section className={styles.card}>
        <h1 className={styles.title}>{t("Расписание приёма")}</h1>
        <p className={styles.muted}>
          {t("Нет проверенных назначений")}{patientName && t(" для пациента {0}", patientName)}{t(". Сначала проверьте препараты на экране «Рецепты».")}
        </p>
        <Link href="/doctor/prescriptions" className={styles.primary}>
          {t("К проверке назначений")}
        </Link>
      </section>
    );
  }

  const impossible = chosen.filter((id) => {
    const check = usable.find((c) => c.id === id)!;
    return !presetTimes({ ingredient: check.drug, timesPerDay: check.times_per_day, meal: meals[id] });
  });

  return (
    <section className={styles.card} aria-labelledby="setup-title">
      <div className={styles.head}>
        <h1 id="setup-title" className={styles.title}>
          {t("Составить расписание")}
        </h1>
        <span className={styles.subtitle}>{patientName}</span>
      </div>

      <ul className={styles.setupList}>
        {usable.map((check) => {
          const times = presetTimes({ ingredient: check.drug, timesPerDay: check.times_per_day, meal: meals[check.id] });
          const on = chosen.includes(check.id);
          const open = outcomeOf(check) === "open";
          return (
            <li key={check.id} className={`${styles.setupItem} ${on ? "" : styles.off}`}>
              <label className={styles.setupCheck}>
                <input
                  type="checkbox"
                  checked={on}
                  onChange={() => setChosen(on ? chosen.filter((id) => id !== check.id) : [...chosen, check.id])}
                />
                <span>
                  <strong>{capital(check.display)}</strong>
                  <span className={styles.muted}> · {regimenLine(check)}</span>
                  {open && <span className={styles.warnBadge}>{t("есть нерешённые предупреждения")}</span>}
                </span>
              </label>
              <label className={styles.mealField}>
                <span className="visually-hidden">{t("Приём пищи для")} {check.display}</span>
                <select
                  value={meals[check.id]}
                  onChange={(event) => setMeals({ ...meals, [check.id]: event.target.value as Meal })}
                  disabled={!on}
                >
                  {MEALS.map((meal) => (
                    <option key={meal} value={meal}>
                      {MEAL_LABEL[meal]}
                    </option>
                  ))}
                </select>
              </label>
              <span className={times ? styles.preview : styles.previewBad}>
                {times ? times.map(formatTime).join(" · ") : t("так не получится")}
              </span>
            </li>
          );
        })}
      </ul>

      <div className={styles.setupFoot}>
        <label className={styles.dateField}>
          <span>{t("Первый день")}</span>
          <input type="date" value={start} min={today} onChange={(event) => setStart(event.target.value)} />
        </label>
        <p className={styles.muted}>
          {impossible.length > 0
            ? t("Для отмеченных «так не получится» выберите другой приём пищи или уберите препарат.")
            : t("Время подберётся по правилам: число приёмов, интервал между ними и приём пищи. Потом его можно поменять.")}
        </p>
        <button
          type="button"
          className={styles.primary}
          disabled={busy || chosen.length === 0 || impossible.length > 0 || !start || start < today}
          onClick={() => onCreate(chosen, Object.fromEntries(chosen.map((id) => [id, meals[id]])), start)}
        >
          {busy ? t("Составляем…") : t("Составить")}
        </button>
      </div>
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
