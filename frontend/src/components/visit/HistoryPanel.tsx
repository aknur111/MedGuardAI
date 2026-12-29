"use client";

import { useEffect, useState } from "react";
import { AlertTriangleIcon, BookmarkIcon, HeartIcon, PillIcon } from "@/components/icons";
import { api, ApiError } from "@/lib/api";
import type { HistoryItem } from "@/lib/visits";
import styles from "./Visit.module.css";
import { tr, useT } from "@/lib/i18n";

const ORDER: HistoryItem["kind"][] = ["allergy", "condition", "medication", "past_illness", "note"];
const LABEL: Record<HistoryItem["kind"], string> = {
  allergy: "Аллергия",
  condition: "Хроническое",
  medication: "Принимает",
  past_illness: "Перенесённое",
  note: "Заметка",
};

function icon(kind: HistoryItem["kind"]) {
  if (kind === "allergy") return <AlertTriangleIcon size={18} />;
  if (kind === "condition" || kind === "past_illness") return <HeartIcon size={18} />;
  if (kind === "medication") return <PillIcon size={18} />;
  return <BookmarkIcon size={18} />;
}

// "Из истории пациента": the active entries the doctor should see while writing.
export default function HistoryPanel({ patientId }: { patientId: number | null }) {
  const t = useT();
  const [state, setState] = useState<{ id: number; items: HistoryItem[] } | { id: number; error: string } | null>(null);

  useEffect(() => {
    if (patientId === null) return;
    let cancelled = false;
    api
      .patientHistory(patientId)
      .then((items) => !cancelled && setState({ id: patientId, items }))
      .catch(
        (caught) =>
          !cancelled &&
          setState({ id: patientId, error: caught instanceof ApiError ? caught.message : tr("Не удалось загрузить историю") }),
      );
    return () => {
      cancelled = true;
    };
  }, [patientId]);

  const current = state && state.id === patientId ? state : null;
  const items =
    current && "items" in current
      ? current.items
          .filter((item) => item.status === "active")
          .sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind))
      : [];

  return (
    <aside className={styles.history} aria-label={t("Из истории пациента")}>
      <div className={styles.historyHead}>
        <h2 className={styles.historyTitle}>{t("Из истории пациента")}</h2>
      </div>
      {patientId === null && <p className={styles.muted}>{t("Выберите пациента.")}</p>}
      {patientId !== null && !current && <p className={styles.muted}>{t("Загружаем историю…")}</p>}
      {current && "error" in current && <p className={styles.errorText}>{current.error}</p>}
      {current && "items" in current && items.length === 0 && <p className={styles.muted}>{t("В истории пока нет записей.")}</p>}
      <ul className={styles.historyList}>
        {items.map((item) => (
          <li key={item.id} className={styles.historyItem}>
            <span className={`${styles.historyIcon} ${styles[`h_${item.kind}`]}`} aria-hidden="true">
              {icon(item.kind)}
            </span>
            <span>
              <strong>{t(LABEL[item.kind])}</strong> {item.title}
              {item.details && `, ${item.details}`}
              {item.code && <span className={styles.code}> {item.code}</span>}
              {item.source === "patient_reported" && <span className={styles.badge}>{t("со слов пациента")}</span>}
              {!item.mapped && <span className={styles.badgeWarn}>{t("не распознан")}</span>}
            </span>
          </li>
        ))}
      </ul>
    </aside>
  );
}
