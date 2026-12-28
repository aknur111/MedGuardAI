"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { useDoctor } from "@/components/doctor/DoctorContext";
import { ShieldCheckIcon, SearchIcon, UploadIcon } from "@/components/icons";
import PatientPicker from "@/components/visit/PatientPicker";
import { api, ApiError } from "@/lib/api";
import type { PatientListItem } from "@/lib/patients";
import {
  columnOf,
  COLUMNS,
  counts,
  infoAlerts,
  KIND_LABEL,
  openAlerts,
  outcomeOf,
  sentence,
  sourceLine,
  toProposal,
  type Checked,
  type DrugOut,
  type ProposalDraft,
} from "@/lib/prescriptions";
import DrugSearch from "./DrugSearch";
import MedicineCard from "./MedicineCard";
import styles from "./Check.module.css";
import { useT } from "@/lib/i18n";

// Prototype page 7: the result of the safety check of the proposed medicines, in
// three levels plus informational notes (FR-20, FR-27 to FR-29, NFR-11).
export default function CheckScreen() {
  const t = useT();
  const { visit, selectedId, setSelectedId, checks, setChecks, checkPatient, setCheckPatient, setSchedule } = useDoctor();
  const router = useRouter();
  const [patient, setPatientState] = useState<PatientListItem | null>(checkPatient ?? visit?.patient ?? null);

  const [searching, setSearching] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openInfo, setOpenInfo] = useState<number | null>(null);

  const mine = patient ? checks.filter((check) => check.patient_id === patient.id) : [];
  const totals = counts(mine);
  // Informational notes with the medicine name the doctor picked.
  const info = mine.flatMap((check) => infoAlerts([check]).map((alert) => ({ alert, display: check.display })));
  // Counted from the decisions themselves, so the footer is right right after an answer.
  const open = mine.flatMap((check) => openAlerts(check));
  const openCritical = open.filter((a) => a.level === "critical").length;
  const openReview = open.length - openCritical;
  const visitId = visit && patient && visit.patient.id === patient.id ? visit.id : null;

  const choosePatient = useCallback(
    (next: PatientListItem) => {
      setPatientState(next);
      setCheckPatient(next);
      setSelectedId(next.id);
      setError(null);
    },
    [setSelectedId, setCheckPatient],
  );

  async function check(drug: DrugOut, draft: ProposalDraft) {
    if (!patient) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.propose(patient.id, toProposal(drug.id, draft, visitId));
      setChecks((all) => [...all, { ...result, display: drug.name }]);
      setSearching(false);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : t("Проверка не ответила. Попробуйте ещё раз."));
    } finally {
      setBusy(false);
    }
  }

  function replace(updated: Checked) {
    setChecks((all) => all.map((item) => (item.id === updated.id ? updated : item)));
  }

  return (
    <div className={styles.screen}>
      <header className={styles.bar}>
        <span className={styles.barIcon} aria-hidden="true">
          <ShieldCheckIcon size={24} />
        </span>
        <h1 className={styles.title}>{t("Результат проверки")}</h1>
        <div className={styles.patient}>
          <PatientPicker patient={patient} preferredId={visit?.patient.id ?? selectedId} onChange={choosePatient} locked={busy} />
        </div>
        <div className={styles.counters} aria-label={t("Итог")}>
          <span className={`${styles.counter} ${styles.n_ok}`}>{t("Можно:")} {totals.ok}</span>
          <span className={`${styles.counter} ${styles.n_caution}`}>{t("Осторожно:")} {totals.caution}</span>
          <span className={`${styles.counter} ${styles.n_no}`}>{t("Нельзя:")} {totals.no}</span>
        </div>
        <button type="button" className={styles.find} onClick={() => setSearching(true)} disabled={!patient}>
          <SearchIcon size={18} />
          {t("Найти препарат")}
        </button>
        {searching && <DrugSearch busy={busy} onCheck={check} onClose={() => setSearching(false)} />}
      </header>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      <div
        className={styles.columns}
        // An empty column gives its width to the others (NFR-11: more text per line).
        style={{
          gridTemplateColumns: mine.length === 0 ? undefined : COLUMNS.map((c) =>
            mine.some((item) => columnOf(item) === c.key) || (c.key === "look" && info.length > 0) ? "minmax(0, 1fr)" : "minmax(190px, 0.45fr)",
          ).join(" "),
        }}
      >
        {COLUMNS.map((column) => {
          const items = mine.filter((item) => columnOf(item) === column.key);
          const filled = items.length > 0 || (column.key === "look" && info.length > 0);
          return (
            <section
              key={column.key}
              className={`${styles.column} ${mine.length > 0 && !filled ? styles.narrow : ""}`}
              aria-labelledby={`col-${column.key}`}
            >
              <h2 id={`col-${column.key}`} className={styles.columnTitle}>
                <span className={`${styles.columnDot} ${styles[`d_${column.key}`]}`} />
                {column.title}
                <span className={styles.columnHint}>{column.hint}</span>
              </h2>
              <div className={styles.columnBody}>
                {items.map((item) => (
                  <MedicineCard key={item.id} check={item} onChanged={replace} />
                ))}
                {column.key === "look" &&
                  info.map(({ alert, display }) => (
                    <div key={alert.id} className={styles.info}>
                      <button
                        type="button"
                        className={styles.infoHead}
                        aria-expanded={openInfo === alert.id}
                        onClick={() => setOpenInfo(openInfo === alert.id ? null : alert.id)}
                      >
                        <span className={styles.infoKind}>{KIND_LABEL[alert.kind]}</span>
                        {display} + {alert.conflicting}
                      </button>
                      {openInfo === alert.id && (
                        <div className={styles.infoBody}>
                          <p>
                            {sentence(alert.mechanism)} {sentence(alert.patient_factor)} → {alert.recommendation}
                          </p>
                          <p className={styles.source}>{t("Источник:")} {sourceLine(alert)}</p>
                        </div>
                      )}
                    </div>
                  ))}
                {items.length === 0 && (column.key !== "look" || info.length === 0) && (
                  <p className={styles.empty}>{mine.length === 0 ? "—" : t("Пусто")}</p>
                )}
              </div>
            </section>
          );
        })}
      </div>

      <footer className={styles.footer}>
        <p className={styles.footerText}>
          {!patient
            ? t("Выберите пациента.")
            : mine.length === 0
              ? t("Найдите препарат по названию — проверка запустится сразу.")
              : open.length > 0
                ? t("Ждут решения: «нельзя» — {0}, «осторожно» — {1}. Примите риск с комментарием или не назначайте.", openCritical, openReview)
                : t("Все предупреждения решены. Принятые риски видны в карте пациента и в журнале.")}
        </p>
        <Link href="/doctor/visit" className={styles.secondary}>
          {t("Изменить запись приёма")}
        </Link>
        <button type="button" className={styles.outlineLarge} onClick={() => window.print()} disabled={mine.length === 0}>
          <UploadIcon size={18} />
          {t("Экспорт PDF")}
        </button>
        <button
          type="button"
          className={styles.primaryLarge}
          disabled={!mine.some((check) => outcomeOf(check) !== "cancelled")}
          onClick={() => {
            setSchedule(null);
            router.push("/doctor/schedule");
          }}
        >
          {t("Составить расписание")}
        </button>
      </footer>
    </div>
  );
}
