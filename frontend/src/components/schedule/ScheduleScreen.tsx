"use client";

import Link from "next/link";
import { useState } from "react";
import { useDoctor } from "@/components/doctor/DoctorContext";
import { CheckIcon } from "@/components/icons";
import { api, ApiError } from "@/lib/api";
import { useToday } from "@/lib/doctorData";
import { formatTime, MEAL_LABEL, MEAL_TIMES, parseTime, violations, type Meal } from "@/lib/scheduleRules";
import {
  addDays,
  courseEnd,
  courseText,
  dayMonth,
  daysBetween,
  intakesOn,
  STATUS_LABEL,
  weekday,
  type ScheduleItem,
  type ScheduleOut,
} from "@/lib/schedules";
import ScheduleSetup from "./ScheduleSetup";
import styles from "./Schedule.module.css";
import { plural, tr, useT } from "@/lib/i18n";

function message(error: unknown, fallback: string) {
  if (error instanceof ApiError) {
    if (/changed or cancelled/.test(error.message)) {
      return tr("Одно из назначений уже изменено или отменено — уберите его из расписания.");
    }
    if (/Critical alerts need a decision/.test(error.message)) {
      return tr("Сначала решите предупреждения «нельзя»: примите риск с комментарием или не назначайте препарат.");
    }
    if (/Only your own prescriptions/.test(error.message)) return tr("В расписание можно включить только свои назначения этому пациенту.");
    if (/Only a draft/.test(error.message)) return tr("Утверждённое расписание уже не меняется — составьте новое.");
    if (/Choose the meal relation/.test(error.message)) return tr("Выберите приём пищи для каждого препарата.");
    return error.message;
  }
  return fallback;
}

function capital(text: string) {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

// Prototype page 8: the intake schedule of the checked medicines (FR-33). The doctor
// moves times within the rules and approves it; only then does the patient see it.
export default function ScheduleScreen() {
  const t = useT();
  const { checks, checkPatient, visit, schedule, setSchedule } = useDoctor();
  const patient = checkPatient ?? visit?.patient ?? null;
  const patientChecks = patient ? checks.filter((check) => check.patient_id === patient.id) : [];
  const today = useToday();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function create(ids: number[], relations: Record<number, Meal>, start: string) {
    if (!patient) return;
    setBusy(true);
    setError(null);
    try {
      setSchedule(await api.createSchedule(patient.id, { prescription_ids: ids, relations, start_date: start }));
    } catch (caught) {
      setError(message(caught, t("Не удалось составить расписание")));
    } finally {
      setBusy(false);
    }
  }

  if (!today) return null;

  if (!patient) {
    return (
      <section className={styles.card}>
        <h1 className={styles.title}>{t("Расписание приёма")}</h1>
        <p className={styles.muted}>{t("Расписание составляется из проверенных назначений пациента.")}</p>
        <Link href="/doctor/prescriptions" className={styles.primary}>
          {t("К проверке назначений")}
        </Link>
      </section>
    );
  }

  if (!schedule || schedule.patient_id !== patient.id) {
    return (
      <ScheduleSetup
        patientName={patient.full_name}
        checks={patientChecks}
        today={today}
        busy={busy}
        error={error}
        onCreate={create}
      />
    );
  }

  const names = Object.fromEntries(patientChecks.map((check) => [check.id, check.display]));
  return <ScheduleView key={schedule.id} schedule={schedule} patientName={patient.full_name} names={names} today={today} />;
}

function ScheduleView({
  schedule,
  patientName,
  names,
  today,
}: {
  schedule: ScheduleOut;
  patientName: string;
  names: Record<number, string>;
  today: string;
}) {
  const t = useT();
  const { setSchedule } = useDoctor();
  const end = courseEnd(schedule);
  const inCourse = today >= schedule.start_date && today <= end;
  const [day, setDay] = useState(inCourse ? today : schedule.start_date);
  const [weekStart, setWeekStart] = useState(schedule.start_date);
  const [editing, setEditing] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const draft = schedule.status === "draft";
  const intakes = intakesOn(schedule, day);
  const week = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i));
  const nameOf = (item: ScheduleItem) => capital(names[item.prescription_id] ?? item.drug);
  const editedItem = schedule.items.find((item) => item.id === editing) ?? null;

  async function approve() {
    setBusy(true);
    setError(null);
    try {
      setSchedule(await api.approveSchedule(schedule.id));
    } catch (caught) {
      setError(message(caught, t("Не удалось утвердить расписание")));
      // A blocked approval stores the new alerts: show them.
      try {
        setSchedule(await api.schedule(schedule.id));
      } catch {
        // Keep what is shown.
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={styles.screen}>
      <div className={styles.head}>
        <h1 className={styles.title}>{t("Расписание приёма")}</h1>
        <span className={styles.subtitle}>
          {patientName} {t("· курс")} {courseText(schedule.start_date, end)}
        </span>
        <span className={`${styles.status} ${styles[`s_${schedule.status}`]}`}>{STATUS_LABEL[schedule.status]}</span>
      </div>

      <div className={styles.columns}>
        <section className={styles.card} aria-labelledby="day-title">
          <div className={styles.dayHead}>
            <h2 id="day-title" className={styles.cardTitle}>
              {day === today ? t("Сегодня") : capital(weekday(day))}, {dayMonth(day)}
            </h2>
            <span className={styles.count}>
              {intakes.length} {plural(intakes.length, ["приём", "приёма", "приёмов"], ["intake", "intakes"])}
            </span>
          </div>

          {intakes.length === 0 && <p className={styles.muted}>{t("В этот день приёмов нет.")}</p>}
          <ul className={styles.intakes}>
            {intakes.map((intake) => (
              <li key={`${intake.item.id}-${intake.time}`}>
                <button
                  type="button"
                  className={`${styles.intake} ${editing === intake.item.id ? styles.intakeActive : ""}`}
                  onClick={() => draft && setEditing(editing === intake.item.id ? null : intake.item.id)}
                  disabled={!draft}
                  aria-expanded={draft ? editing === intake.item.id : undefined}
                >
                  <span className={styles.time}>{intake.time}</span>
                  <span className={styles.intakeText}>
                    <strong>
                      {nameOf(intake.item)} {intake.item.dose_mg} {t("мг")}
                    </strong>
                    <span className={styles.muted}>
                      {MEAL_LABEL[intake.item.meal]} {t("· день")} {intake.dayOfCourse} {t("из")} {intake.courseDays}
                    </span>
                  </span>
                  {draft && <span className={styles.editHint}>{t("изменить")}</span>}
                </button>
              </li>
            ))}
          </ul>

          {editedItem && draft && (
            <TimesEditor
              key={editedItem.id}
              schedule={schedule}
              item={editedItem}
              name={nameOf(editedItem)}
              onDone={(next) => {
                if (next) setSchedule(next);
                setEditing(null);
              }}
            />
          )}
        </section>

        <section className={styles.card} aria-labelledby="week-title">
          <div className={styles.dayHead}>
            <h2 id="week-title" className={styles.cardTitle}>
              {t("Неделя")}
            </h2>
            <span className={styles.pager}>
              <button type="button" onClick={() => setWeekStart(addDays(weekStart, -7))} disabled={weekStart <= schedule.start_date} aria-label={t("Раньше")}>
                ‹
              </button>
              <button type="button" onClick={() => setWeekStart(addDays(weekStart, 7))} disabled={addDays(weekStart, 7) > end} aria-label={t("Позже")}>
                ›
              </button>
            </span>
          </div>
          <ol className={styles.week}>
            {week.map((date) => {
              const count = intakesOn(schedule, date).length;
              return (
                <li key={date}>
                  <button
                    type="button"
                    className={`${styles.weekDay} ${date === day ? styles.weekActive : ""} ${date === today ? styles.weekToday : ""}`}
                    onClick={() => setDay(date)}
                    aria-pressed={date === day}
                    aria-label={t("{0}, {1}: {2} приёмов", weekday(date), dayMonth(date), count)}
                  >
                    <span className={styles.weekName}>{weekday(date)}</span>
                    <span className={styles.weekNumber}>{Number(date.slice(8, 10))}</span>
                    <span className={styles.dots} aria-hidden="true">
                      {Array.from({ length: Math.min(count, 8) }, (_, i) => (
                        <span key={i} className={styles.dot} />
                      ))}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>

          <div className={styles.summary}>
            <strong>
              {schedule.items.length} {plural(schedule.items.length, ["препарат", "препарата", "препаратов"], ["medicine", "medicines"])},{" "}
              {daysBetween(schedule.start_date, end) + 1} {t("дн.")}
            </strong>
            <span>
              {draft
                ? t("Пациент увидит расписание после утверждения.")
                : schedule.status === "approved"
                  ? t("Утверждено. Пациент видит это расписание и получит напоминания.")
                  : t("Заменено более новым расписанием.")}
            </span>
          </div>

          <div>
            <span className={styles.label}>{t("Режим дня")}</span>
            <div className={styles.chips}>
              {[t("завтрак"), t("обед"), t("ужин")].map((meal, i) => (
                <span key={meal} className={styles.chip}>
                  {meal} {formatTime(MEAL_TIMES[i])}
                </span>
              ))}
            </div>
            <p className={styles.muted}>
              {t("Время можно менять: правила сохранятся — число приёмов, минимальный интервал между ними (и через полночь) и связь с едой.")}
            </p>
          </div>

          {schedule.blocking_alerts.length > 0 && (
            <div className={styles.blocking} role="status">
              <strong>{t("Утвердить нельзя: есть предупреждения «нельзя» без принятого риска")}</strong>
              <ul>
                {schedule.blocking_alerts.map((alert) => (
                  <li key={alert.id}>
                    {capital(names[alert.prescription_id] ?? alert.drug)} + {alert.conflicting}: {alert.recommendation}
                  </li>
                ))}
              </ul>
              <Link href="/doctor/prescriptions" className={styles.link}>
                {t("Решить на экране проверки →")}
              </Link>
            </div>
          )}

          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}

          <div className={styles.buttons}>
            {draft && (
              <button type="button" className={styles.dark} onClick={approve} disabled={busy || editing !== null}>
                {busy ? t("Проверяем…") : t("Утвердить и отправить пациенту")}
              </button>
            )}
            {schedule.status === "approved" && (
              <span className={styles.approved}>
                <CheckIcon size={16} /> {t("Отправлено пациенту")}
              </span>
            )}
            <button type="button" className={styles.outline} onClick={() => window.print()}>
              {t("Экспорт PDF")}
            </button>
            <button type="button" className={styles.ghost} onClick={() => setSchedule(null)}>
              {t("Новое расписание")}
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}

// The times of one medicine; checked with the rules as the doctor types (FR-33).
function TimesEditor({
  schedule,
  item,
  name,
  onDone,
}: {
  schedule: ScheduleOut;
  item: ScheduleItem;
  name: string;
  onDone: (schedule: ScheduleOut | null) => void;
}) {
  const t = useT();
  const [times, setTimes] = useState(item.times);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const minutes = times.map(parseTime);
  const ingredient = item.drug;
  const problems = minutes.some((m) => m === null)
    ? [t("Введите время в формате ЧЧ:ММ")]
    : violations({ ingredient, timesPerDay: item.times.length, meal: item.meal }, minutes as number[]);
  const changed = [...times].sort().join() !== [...item.times].sort().join();

  async function save() {
    setBusy(true);
    setError(null);
    try {
      onDone(await api.editScheduleTimes(schedule.id, item.id, times));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : t("Не удалось сохранить время"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className={styles.editor}
      onSubmit={(event) => {
        event.preventDefault();
        if (problems.length === 0 && changed) save();
      }}
    >
      <strong>
        {name}: {MEAL_LABEL[item.meal]}, {item.times.length} {t("раз в день")}
      </strong>
      <div className={styles.timeInputs}>
        {times.map((value, index) => (
          <label key={index}>
            <span className="visually-hidden">{t("Приём")} {index + 1}</span>
            <input type="time" step={300} value={value} onChange={(event) => setTimes(times.map((t, i) => (i === index ? event.target.value : t)))} />
          </label>
        ))}
      </div>
      {problems.length > 0 ? (
        <ul className={styles.problems} role="alert">
          {problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      ) : (
        <p className={styles.ok}>{t("Правила соблюдены.")}</p>
      )}
      {error && <p className={styles.error}>{error}</p>}
      <div className={styles.editorButtons}>
        <button type="button" className={styles.ghost} onClick={() => onDone(null)}>
          {t("Отмена")}
        </button>
        <button type="submit" className={styles.primary} disabled={busy || problems.length > 0 || !changed}>
          {busy ? t("Сохраняем…") : t("Сохранить время")}
        </button>
      </div>
    </form>
  );
}
