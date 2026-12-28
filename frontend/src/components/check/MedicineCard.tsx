"use client";

import { useState } from "react";
import { AlertTriangleIcon, PillIcon } from "@/components/icons";
import { api, ApiError } from "@/lib/api";
import {
  columnOf,
  commentError,
  doseLine,
  explanationModeText,
  KIND_LABEL,
  LEVEL_LABEL,
  mainAlerts,
  outcomeOf,
  regimenLine,
  sentence,
  sourceLine,
  sourceShort,
  type AlertOut,
  type Checked,
} from "@/lib/prescriptions";
import styles from "./Check.module.css";
import { useT } from "@/lib/i18n";

function capital(text: string) {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

// One alert, compact as FR-28 asks: level, the two items and the action, then the
// mechanism with the patient factor, then the source with version and date.
// «подробнее» shows the whole rule text first; the model's explanation (MED-33) is a
// separate step and always says how it was made.
function AlertLines({ alert, proposed }: { alert: AlertOut; proposed: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [explanation, setExplanation] = useState<{ text: string; mode: string | null; sources: string[] } | null>(null);
  const [loading, setLoading] = useState(false);
  const reason = `${sentence(alert.mechanism)} ${sentence(alert.patient_factor)}`;
  const full = `${reason} → ${alert.recommendation}`;

  async function explain() {
    if (alert.explanation) {
      setExplanation({ text: alert.explanation, mode: alert.explanation_mode, sources: [] });
      return;
    }
    setLoading(true);
    try {
      const answer = await api.explainAlert(alert.id);
      setExplanation({
        text: answer.text,
        mode: answer.mode,
        sources: answer.passages.map((p) => `${p.source}, ${p.section}`),
      });
    } catch {
      setExplanation({ text: t("Объяснение сейчас недоступно."), mode: null, sources: [] });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className={`${styles.alert} ${styles[`a_${alert.level}`]}`}>
      <p className={styles.alertHead}>
        <span className={styles.levelChip}>
          <AlertTriangleIcon size={11} />
          {LEVEL_LABEL[alert.level]}
        </span>
        <span className={styles.alertItems} title={`${proposed} + ${alert.conflicting} (${KIND_LABEL[alert.kind]})`}>
          {proposed} + {alert.conflicting}
          <span className={styles.alertKind}> · {KIND_LABEL[alert.kind]}</span>
        </span>
      </p>
      <p className={`${styles.alertAction} ${open ? "" : styles.oneLine}`} title={open ? undefined : alert.recommendation}>
        → {alert.recommendation}
      </p>
      <p className={`${styles.alertText} ${open ? "" : styles.oneLine}`} title={open ? undefined : full}>
        {reason}
      </p>
      <p className={styles.source}>
        <span className={open ? styles.sourceFull : styles.sourceText} title={sourceLine(alert)}>
          {open ? t("Источник: {0} · правило {1}", sourceLine(alert), alert.rule_code) : sourceShort(alert)}
        </span>
        <button type="button" className={styles.inlineLink} onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? t("свернуть") : t("подробнее")}
        </button>
      </p>
      {open && !explanation && (
        <button type="button" className={styles.explainButton} onClick={explain} disabled={loading}>
          {loading ? t("Модель пишет объяснение…") : t("Объяснение модели")}
        </button>
      )}
      {open && explanation && (
        <div className={styles.explanation}>
          <span className={styles.explanationMode}>{explanationModeText(explanation.mode)}</span>
          <p>{explanation.text}</p>
          {explanation.sources.length > 0 && <p className={styles.explanationSources}>{t("По:")} {explanation.sources.join("; ")}</p>}
        </div>
      )}
    </div>
  );
}

export default function MedicineCard({ check, onChanged }: { check: Checked; onChanged: (check: Checked) => void }) {
  const t = useT();
  const [accepting, setAccepting] = useState(false);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const column = columnOf(check);
  const outcome = outcomeOf(check);
  const dose = doseLine(check);
  const alerts = mainAlerts(check);

  // Answers every open alert of this medicine, then reloads it from the API.
  async function decide(action: "accept_risk" | "cancel") {
    const text = action === "accept_risk" ? comment : "";
    if (action === "accept_risk") {
      const problem = commentError(text);
      setError(problem);
      if (problem) return;
    }
    setBusy(true);
    setError(null);
    try {
      for (const alert of alerts.filter((a) => a.decision === null)) {
        try {
          await api.decideAlert(alert.id, action, action === "accept_risk" ? text.trim() : null);
        } catch (caught) {
          // Already answered (409), for example in another tab: the reload shows it.
          if (!(caught instanceof ApiError && caught.status === 409)) throw caught;
        }
      }
      onChanged({ ...(await api.prescription(check.id)), display: check.display });
      setAccepting(false);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : t("Не удалось сохранить решение"));
    } finally {
      setBusy(false);
    }
  }

  const accepted = alerts.find((a) => a.decision?.action === "accept_risk")?.decision?.comment;

  return (
    <article className={`${styles.medicine} ${styles[`c_${column}`]} ${outcome === "cancelled" ? styles.cancelled : ""}`}>
      <div className={styles.medHead}>
        <span className={styles.medIcon} aria-hidden="true">
          <PillIcon size={18} />
        </span>
        <div>
          <div className={styles.nameRow}>
            <h3 className={styles.medName}>{capital(check.display)}</h3>
            <span className={`${styles.dose} ${styles[`dose_${dose.tone}`]}`}>
              <span className={styles.doseDot} />
              {dose.text}
            </span>
          </div>
          <p className={styles.regimen} title={regimenLine(check)}>
            {regimenLine(check)}
          </p>
        </div>
      </div>

      {alerts.map((alert) => (
        <AlertLines key={alert.id} alert={alert} proposed={check.display} />
      ))}

      {alerts.length === 0 && check.summary !== "insufficient_data" && (
        <p className={styles.clear}>{t("Взаимодействий, аллергий, противопоказаний и дублей не найдено.")}</p>
      )}
      {check.gaps.length > 0 && (
        <p className={styles.gaps}>{t("Недостаточно данных:")} {check.gaps.join("; ")}.</p>
      )}

      {outcome === "open" && !accepting && (
        <div className={styles.medButtons}>
          <button type="button" className={styles.outline} onClick={() => setAccepting(true)} disabled={busy}>
            {column === "caution" ? t("С обоснованием…") : t("Принять риск…")}
          </button>
          <button type="button" className={styles.ghost} onClick={() => decide("cancel")} disabled={busy}>
            {t("Не назначать")}
          </button>
        </div>
      )}
      {accepting && (
        <form
          className={styles.acceptForm}
          onSubmit={(event) => {
            event.preventDefault();
            decide("accept_risk");
          }}
        >
          <label className={styles.field}>
            <span>{t("Почему вы принимаете риск (обязательно)")}</span>
            <textarea
              className={styles.input}
              rows={2}
              maxLength={1000}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              autoFocus
            />
          </label>
          <div className={styles.medButtons}>
            <button type="button" className={styles.ghost} onClick={() => setAccepting(false)} disabled={busy}>
              {t("Отмена")}
            </button>
            <button type="submit" className={styles.danger} disabled={busy || !comment.trim()}>
              {busy ? t("Сохраняем…") : t("Принять риск")}
            </button>
          </div>
        </form>
      )}
      {outcome === "accepted" && <p className={styles.decided}>{t("Риск принят: «")}{accepted}»</p>}
      {outcome === "cancelled" && <p className={styles.decidedMuted}>{t("Не назначено")}</p>}
      {error && (
        <p className={styles.errorText} role="alert">
          {error}
        </p>
      )}
    </article>
  );
}
