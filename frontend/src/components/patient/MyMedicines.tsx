"use client";

import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { useToday } from "@/lib/doctorData";
import { mySchedules } from "@/lib/patientData";
import { MEAL_LABEL } from "@/lib/scheduleRules";
import { addDays, courseEnd, courseText, dayMonth, intakesOn, weekday, type ScheduleOut } from "@/lib/schedules";
import styles from "./Patient.module.css";
import { tr, type Lang, useLang, useT } from "@/lib/i18n";

// Russian names for the substances, as the patient knows them from the label.
const RU: Record<string, string> = {
  omeprazole: "Омепразол",
  azithromycin: "Азитромицин",
  paracetamol: "Парацетамол",
  cetirizine: "Цетиризин",
  ibuprofen: "Ибупрофен",
  amoxicillin: "Амоксициллин",
  metformin: "Метформин",
  naproxen: "Напроксен",
  diclofenac: "Диклофенак",
  warfarin: "Варфарин",
  lisinopril: "Лизиноприл",
  enalapril: "Эналаприл",
  losartan: "Лозартан",
  atorvastatin: "Аторвастатин",
  simvastatin: "Симвастатин",
  levothyroxine: "Левотироксин",
  salbutamol: "Сальбутамол",
  sertraline: "Сертралин",
  carbamazepine: "Карбамазепин",
  clarithromycin: "Кларитромицин",
};

// The Russian name in the Russian interface, the generic name in the English one.
function drugName(drug: string, lang: Lang): string {
  if (lang === "en") return drug.charAt(0).toUpperCase() + drug.slice(1);
  return RU[drug] ?? drug;
}

// Prototype page 16: the intake schedule the doctor approved (FR-35). A draft is never
// shown; marking intakes as taken needs an API that does not exist yet.
export default function MyMedicines() {
  const t = useT();
  const lang = useLang();
  const today = useToday();
  const [state, setState] = useState<ScheduleOut[] | "not_available" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [day, setDay] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    mySchedules()
      .then((result) => !cancelled && setState(result))
      .catch((caught) => !cancelled && setError(caught instanceof ApiError ? caught.message : tr("Не удалось загрузить расписание")));
    return () => {
      cancelled = true;
    };
  }, []);

  if (!today) return null;
  const schedules = Array.isArray(state) ? state.filter((s) => s.status === "approved") : [];
  // Schedules of different doctors run side by side (an older one of the same doctor is
  // already superseded on the server), so their intakes are shown together.
  const merged: ScheduleOut | null = schedules.length
    ? { ...schedules[0], items: schedules.flatMap((s) => s.items), start_date: schedules.map((s) => s.start_date).sort()[0] }
    : null;
  const end = merged ? courseEnd(merged) : null;
  const shownDay = day ?? (merged && today >= merged.start_date && end && today <= end ? today : merged?.start_date ?? today);
  const intakes = merged ? intakesOn(merged, shownDay) : [];
  const week = merged ? Array.from({ length: 7 }, (_, i) => addDays(merged.start_date, i)) : [];

  return (
    <div className={styles.page}>
      <div>
        <span className={styles.step}>{t("Курс лечения")}</span>
        <h1 className={styles.title}>{t("Мои лекарства")}</h1>
      </div>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
      {state === null && !error && <p className={styles.muted}>{t("Загружаем расписание…")}</p>}
      {state === "not_available" && (
        <section className={`${styles.card} ${styles.narrow}`}>
          <h2 className={styles.cardTitle}>{t("Расписание скоро появится здесь")}</h2>
          <p className={styles.muted}>
            {t("Утверждённое врачом расписание приёма будет показано на этом экране. Сервер пока не отдаёт его пациенту (задача MED-53).")}
          </p>
        </section>
      )}
      {Array.isArray(state) && !merged && (
        <section className={`${styles.card} ${styles.narrow}`}>
          <h2 className={styles.cardTitle}>{t("Утверждённого расписания нет")}</h2>
          <p className={styles.muted}>{t("Расписание появится, когда врач его составит и утвердит после приёма.")}</p>
        </section>
      )}

      {merged && end && (
        <div className={styles.medicinesLayout}>
          <section className={styles.card} aria-labelledby="med-day">
            <div className={styles.groupHead}>
              <h2 id="med-day" className={styles.cardTitle}>
                {shownDay === today ? t("Сегодня") : weekday(shownDay)}, {dayMonth(shownDay)}
              </h2>
              <span className={styles.muted}>{t("курс")} {courseText(merged.start_date, end)}</span>
            </div>
            {intakes.length === 0 && <p className={styles.muted}>{t("В этот день лекарств нет.")}</p>}
            <ul className={styles.entries}>
              {intakes.map((intake) => (
                <li key={`${intake.item.id}-${intake.time}`} className={styles.intakeRow}>
                  <span className={styles.intakeTime}>{intake.time}</span>
                  <span>
                    <strong>
                      {drugName(intake.item.drug, lang)} {intake.item.dose_mg} {t("мг")}
                    </strong>
                    <span className={styles.entryMeta}>
                      {MEAL_LABEL[intake.item.meal]} {t("· день")} {intake.dayOfCourse} {t("из")} {intake.courseDays}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <aside className={styles.card} aria-labelledby="med-week">
            <h2 id="med-week" className={styles.cardTitle}>
              {t("Неделя")}
            </h2>
            <div className={styles.weekRow}>
              {week.map((date) => (
                <button key={date} type="button" className={date === shownDay ? styles.dayActive : styles.dayButton} onClick={() => setDay(date)} aria-pressed={date === shownDay}>
                  <span>{weekday(date)}</span>
                  <strong>{Number(date.slice(8, 10))}</strong>
                  <span>{intakesOn(merged, date).length}</span>
                </button>
              ))}
            </div>
            <p className={styles.note}>{t("Расписание утвердил врач. Если что-то неясно, спросите врача на приёме — сами время приёма не меняйте.")}</p>
          </aside>
        </div>
      )}
    </div>
  );
}
