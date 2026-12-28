"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ApiError } from "@/lib/api";
import { addEntry, myHistory, SOURCE_LABEL, withdrawEntry, type EntryKind } from "@/lib/patientData";
import type { HistoryItem } from "@/lib/patients";
import styles from "./Patient.module.css";
import { tr, useT } from "@/lib/i18n";

const GROUPS: { kind: EntryKind; title: string; add: string; placeholder: string; details: string }[] = [
  { kind: "past_illness", title: "Перенесённые болезни", add: "Болезнь", placeholder: "Например: бронхит", details: "Когда, например 2021" },
  { kind: "condition", title: "Хронические", add: "Хроническое", placeholder: "Например: гастрит", details: "С какого года" },
  { kind: "allergy", title: "Аллергии", add: "Аллергия", placeholder: "Например: пенициллин", details: "Какая реакция" },
  { kind: "medication", title: "Принимаю сейчас", add: "Лекарство", placeholder: "Например: цетиризин 10 мг", details: "Как принимаете" },
];

function year(iso: string) {
  const at = new Date(iso);
  return `${String(at.getDate()).padStart(2, "0")}.${String(at.getMonth() + 1).padStart(2, "0")}.${at.getFullYear()}`;
}

// Prototype page 13: the patient's own history (FR-05). Every entry shows where it came
// from and when it was recorded; the patient adds entries and withdraws own ones.
export default function MyHistory() {
  const t = useT();
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [kind, setKind] = useState<EntryKind>("past_illness");
  const [title, setTitle] = useState("");
  const [details, setDetails] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    myHistory()
      .then((rows) => !cancelled && setItems(rows))
      .catch((caught) => !cancelled && setError(caught instanceof ApiError ? caught.message : tr("Не удалось загрузить историю")));
    return () => {
      cancelled = true;
    };
  }, []);

  const group = GROUPS.find((g) => g.kind === kind)!;
  const active = (items ?? []).filter((item) => item.status === "active");

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const row = await addEntry({ kind, title: title.trim(), details: details.trim() || null });
      setItems((all) => [...(all ?? []), row]);
      setTitle("");
      setDetails("");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : t("Не удалось добавить запись"));
    } finally {
      setBusy(false);
    }
  }

  async function withdraw(item: HistoryItem) {
    setError(null);
    try {
      const row = await withdrawEntry(item.id);
      setItems((all) => (all ?? []).map((e) => (e.id === row.id ? row : e)));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : t("Не удалось убрать запись"));
    }
  }

  return (
    <div className={styles.page}>
      <div>
        <span className={styles.step}>{t("Профиль пациента")}</span>
        <h1 className={styles.title}>{t("Моя история")}</h1>
      </div>

      {items !== null && items.length === 0 && (
        <p className={styles.welcome}>
          {t("Профиль создан. Добавьте болезни, аллергии и лекарства, которые принимаете, — врач увидит их на приёме. Потом можно записаться к врачу.")}
        </p>
      )}

      <div className={styles.historyLayout}>
        <div className={styles.historyMain}>
          <form className={styles.addBar} onSubmit={add} aria-label={t("Добавить запись")}>
            <div className={styles.kinds} role="group" aria-label={t("Что добавить")}>
              {GROUPS.map((g) => (
                <button key={g.kind} type="button" className={kind === g.kind ? styles.kindActive : styles.kind} aria-pressed={kind === g.kind} onClick={() => setKind(g.kind)}>
                  {t(g.add)}
                </button>
              ))}
            </div>
            <label className={styles.grow}>
              <span className="visually-hidden">{t("Название")}</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t(group.placeholder)} maxLength={300} />
            </label>
            <label>
              <span className="visually-hidden">{t("Подробности")}</span>
              <input value={details} onChange={(e) => setDetails(e.target.value)} placeholder={t(group.details)} maxLength={2000} />
            </label>
            <button type="submit" className={styles.primary} disabled={busy || !title.trim()}>
              {t("Добавить")}
            </button>
          </form>

          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
          {items === null && !error && <p className={styles.muted}>{t("Загружаем историю…")}</p>}

          <div className={styles.groups}>
            {GROUPS.map((g) => {
              const rows = active.filter((item) => item.kind === g.kind);
              return (
                <section key={g.kind} className={styles.card} aria-labelledby={`group-${g.kind}`}>
                  <div className={styles.groupHead}>
                    <h2 id={`group-${g.kind}`} className={styles.cardTitle}>
                      {t(g.title)}
                    </h2>
                    <span className={styles.muted}>{rows.length}</span>
                  </div>
                  {rows.length === 0 && <p className={styles.muted}>{t("Пока нет записей.")}</p>}
                  <ul className={styles.entries}>
                    {rows.map((item) => (
                      <li key={item.id} className={styles.entry}>
                        <span>
                          <strong>{item.title}</strong>
                          {item.code && <span className={styles.muted}> {item.code}</span>}
                          <span className={styles.entryMeta}>
                            {item.details && `${item.details} · `}{t("записано")} {year(item.recorded_at)}
                          </span>
                        </span>
                        <span className={`${styles.label} ${styles[`l_${item.source}`]}`}>{SOURCE_LABEL[item.source]}</span>
                        {item.source === "patient_reported" && (
                          <button type="button" className={styles.remove} onClick={() => withdraw(item)} aria-label={t("Убрать: {0}", item.title)}>
                            ×
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                </section>
              );
            })}
          </div>
        </div>

        <aside className={styles.card} aria-label={t("Что увидит врач")}>
          <h2 className={styles.cardTitle}>{t("Что увидит врач")}</h2>
          <p className={styles.muted}>{t("Перед приёмом врач открывает эти записи и сверяет их с вами. Он может подтвердить, исправить или убрать запись.")}</p>
          <p>
            <span className={`${styles.label} ${styles.l_patient_reported}`}>{t("со слов пациента")}</span>
            <span className={styles.muted}> {t("— запись сделали вы, её можно убрать")}</span>
          </p>
          <p>
            <span className={`${styles.label} ${styles.l_doctor_confirmed}`}>{t("подтверждено врачом")}</span>
            <span className={styles.muted}> {t("— врач проверил на приёме")}</span>
          </p>
          <p className={styles.tip}>{t("Не забудьте лекарства без рецепта, витамины и добавки. Из-за них чаще всего возникают конфликты назначений.")}</p>
        </aside>
      </div>
    </div>
  );
}
