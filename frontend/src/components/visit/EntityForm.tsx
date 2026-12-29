"use client";

import { useState } from "react";
import { draftError, ENTRY_KIND_OPTIONS, withField, type Draft } from "@/lib/visits";
import styles from "./Visit.module.css";
import { useT } from "@/lib/i18n";

// Edits one finding, or adds one by hand.
export default function EntityForm({
  initial,
  submitLabel,
  onSubmit,
  onCancel,
  warnRename,
}: {
  initial: Draft;
  submitLabel: string;
  onSubmit: (draft: Draft) => void;
  onCancel: () => void;
  warnRename?: string; // the suggested medicine; renaming it drops the matched substance
}) {
  const t = useT();
  const [draft, setDraft] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof Draft) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setDraft(withField(draft, initial, key, event.target.value));
  const isCondition = draft.kind === "condition" || draft.kind === "past_illness";
  const renamed =
    warnRename !== undefined && draft.title.trim().toLocaleLowerCase("ru") !== warnRename.toLocaleLowerCase("ru");

  return (
    <form
      className={styles.entityForm}
      onSubmit={(event) => {
        event.preventDefault();
        const problem = draftError(draft);
        setError(problem);
        if (!problem) onSubmit(draft);
      }}
    >
      <div className={styles.formRow}>
        <label className={styles.formField}>
          <span className={styles.formLabel}>{t("Тип")}</span>
          <select className={styles.input} value={draft.kind} onChange={set("kind")}>
            {ENTRY_KIND_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label className={`${styles.formField} ${styles.grow}`}>
          <span className={styles.formLabel}>{t("Название")}</span>
          <input className={styles.input} value={draft.title} onChange={set("title")} autoFocus />
        </label>
      </div>
      <div className={styles.formRow}>
        <label className={`${styles.formField} ${styles.grow}`}>
          <span className={styles.formLabel}>{draft.kind === "medication" ? t("Доза и частота") : t("Подробности")}</span>
          <input className={styles.input} value={draft.details} onChange={set("details")} />
        </label>
        {isCondition && (
          <label className={styles.formField}>
            <span className={styles.formLabel}>{t("МКБ-10")}</span>
            <input className={`${styles.input} ${styles.codeInput}`} value={draft.code} onChange={set("code")} placeholder="J03.9" />
          </label>
        )}
      </div>
      {renamed && draft.kind === "medication" && (
        <p className={styles.warnText}>{t("Новое название не сопоставлено с веществом: врач увидит его как «не распознан».")}</p>
      )}
      {error && (
        <p className={styles.errorText} role="alert">
          {error}
        </p>
      )}
      <div className={styles.formButtons}>
        <button type="button" className={styles.ghost} onClick={onCancel}>
          {t("Отмена")}
        </button>
        <button type="submit" className={styles.small}>
          {submitLabel}
        </button>
      </div>
    </form>
  );
}
