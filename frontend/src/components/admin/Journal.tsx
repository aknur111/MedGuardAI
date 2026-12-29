"use client";

import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import {
  actionText,
  actionTone,
  clinicsWithDoctors,
  download,
  exportCsv,
  filterError,
  journal,
  journalTime,
  NO_FILTERS,
  objectText,
  PAGE,
  ROLE_TEXT,
  type EventRow,
  type Filters,
  type JournalKind,
  type Result,
} from "@/lib/adminData";
import type { Role } from "@/lib/roles";
import styles from "./Admin.module.css";
import { tr, useT } from "@/lib/i18n";

const RESULTS: { value: Result | null; label: string }[] = [
  { value: null, label: "Все" },
  { value: "success", label: "Успешные" },
  { value: "failure", label: "Ошибки" },
];

const ROLES: { value: Role | null; label: string }[] = [
  { value: null, label: "Все роли" },
  { value: "doctor", label: "Врачи" },
  { value: "patient", label: "Пациенты" },
  { value: "administrator", label: "Администраторы" },
];

function message(caught: unknown, fallback: string): string {
  return caught instanceof ApiError ? caught.message : fallback;
}

// Prototype pages 21 and 22: the login journal (FR-41) and the event journal (FR-42),
// filtered by clinic, role, date and result, and exported as CSV with the same
// columns (FR-43). A row names the user only by a pseudonym; there is no clinical text.
export default function Journal({ kind }: { kind: JournalKind }) {
  const t = useT();
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  // The rows shown and the filters they were loaded for; while they differ, the view is loading.
  const [view, setView] = useState<{ key: string; rows: EventRow[]; more: boolean } | null>(null);
  const [clinics, setClinics] = useState<{ id: number; name: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [exporting, setExporting] = useState(false);
  const invalid = filterError(filters);
  const key = JSON.stringify([kind, filters]);
  const rows = view?.rows ?? null;
  const more = view?.key === key && view.more;
  const loading = loadingMore || (!invalid && !error && view?.key !== key);

  useEffect(() => {
    let cancelled = false;
    clinicsWithDoctors()
      .then((list) => !cancelled && setClinics(list.map((c) => ({ id: c.clinic_id, name: c.name }))))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (invalid) return;
    let cancelled = false;
    journal(kind, filters)
      .then((list) => !cancelled && setView({ key, rows: list, more: list.length === PAGE }))
      .catch((caught) => !cancelled && setError(message(caught, tr("Не удалось загрузить журнал"))));
    return () => {
      cancelled = true;
    };
  }, [kind, filters, invalid, key]);

  async function loadMore() {
    setLoadingMore(true);
    try {
      const next = await journal(kind, filters, rows?.length ?? 0);
      setView({ key, rows: [...(rows ?? []), ...next], more: next.length === PAGE });
    } catch (caught) {
      setError(message(caught, t("Не удалось загрузить журнал")));
    } finally {
      setLoadingMore(false);
    }
  }

  async function exportView() {
    setExporting(true);
    setError(null);
    try {
      download(await exportCsv(kind, filters));
    } catch (caught) {
      setError(message(caught, t("Не удалось выгрузить журнал")));
    } finally {
      setExporting(false);
    }
  }

  function set<K extends keyof Filters>(name: K, value: Filters[K]) {
    setError(null);
    setFilters((current) => ({ ...current, [name]: value }));
  }

  const changed = JSON.stringify(filters) !== JSON.stringify(NO_FILTERS);
  const title = kind === "logins" ? t("Журнал входов") : t("Журнал событий");
  const list = rows ?? [];

  return (
    <div className={styles.page}>
      <div className={styles.headRow}>
        <div>
          <span className={styles.kicker}>{t("Безопасность и учёт")}</span>
          <h1 className={styles.title}>{title}</h1>
        </div>
        <button
          type="button"
          className={styles.exportButton}
          onClick={exportView}
          disabled={exporting || invalid !== null}
        >
          <span aria-hidden>⤓</span> {exporting ? t("Выгружаем…") : t("Выгрузить CSV")}
        </button>
      </div>

      <section className={styles.card} aria-label={title}>
        <div className={styles.filters} role="group" aria-label={t("Фильтры")}>
          <div className={styles.chips} role="group" aria-label={t("Результат")}>
            {RESULTS.map((r) => (
              <button
                key={t(r.label)}
                type="button"
                className={`${styles.chip} ${filters.result === r.value ? styles.chipOn : ""}`}
                aria-pressed={filters.result === r.value}
                onClick={() => set("result", r.value)}
              >
                {t(r.label)}
              </button>
            ))}
          </div>
          <span className={styles.divider} aria-hidden />
          <div className={styles.chips} role="group" aria-label={t("Роль")}>
            {ROLES.map((r) => (
              <button
                key={t(r.label)}
                type="button"
                className={`${styles.chip} ${filters.role === r.value ? styles.chipOn : ""}`}
                aria-pressed={filters.role === r.value}
                onClick={() => set("role", r.value)}
              >
                {t(r.label)}
              </button>
            ))}
          </div>
        </div>

        <div className={styles.filters}>
          <label className={styles.field}>
            <span>{t("Клиника")}</span>
            <select
              value={filters.clinic_id ?? ""}
              onChange={(e) => set("clinic_id", e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">{t("Все клиники")}</option>
              {clinics.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className={styles.field}>
            <span>{t("С даты")}</span>
            <input type="date" value={filters.date_from} onChange={(e) => set("date_from", e.target.value)} />
          </label>
          <label className={styles.field}>
            <span>{t("По дату")}</span>
            <input type="date" value={filters.date_to} onChange={(e) => set("date_to", e.target.value)} />
          </label>
          {changed && (
            <button type="button" className={styles.ghostButton} onClick={() => {
                setError(null);
                setFilters(NO_FILTERS);
              }}>
              {t("Сбросить фильтры")}
            </button>
          )}
        </div>

        {(invalid || error) && (
          <p className={styles.error} role="alert">
            {invalid ?? error}
          </p>
        )}

        <table className={styles.table}>
          <thead>
            <tr>
              <th>{t("Время")}</th>
              <th>ID</th>
              <th>{t("Роль")}</th>
              {kind === "events" && <th>{t("Действие")}</th>}
              {kind === "events" && <th>{t("Объект")}</th>}
              <th>{t("Результат")}</th>
            </tr>
          </thead>
          <tbody>
            {list.map((row, index) => (
              <tr key={`${row.time}-${index}`}>
                <td className={styles.muted}>{journalTime(row.time)}</td>
                <td className={styles.mono}>{row.user ?? "—"}</td>
                <td>
                  {row.role ? (
                    <span className={`${styles.pill} ${row.role === "doctor" ? styles.pillRed : row.role === "patient" ? styles.pillTeal : styles.pillGrey}`}>
                      {ROLE_TEXT[row.role]}
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
                {kind === "events" && (
                  <td>
                    <span className={`${styles.pill} ${styles[`pill${capital(actionTone(row.action))}`]}`}>
                      {actionText(row.action)}
                    </span>
                  </td>
                )}
                {kind === "events" && <td className={styles.strong}>{objectText(row.object_type)}</td>}
                <td>
                  <span className={`${styles.pill} ${row.result === "success" ? styles.pillOk : styles.pillFail}`}>
                    {row.result === "success" ? t("успешно") : kind === "logins" ? t("вход не выполнен") : t("ошибка")}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {view?.key === key && list.length === 0 && !loading && (
          <p className={styles.muted}>{t("Нет записей для выбранных фильтров.")}</p>
        )}
        {loading && <p className={styles.muted}>{t("Загружаем…")}</p>}
        {more && !loading && (
          <button type="button" className={styles.ghostButton} onClick={loadMore}>
            {t("Показать ещё")}
          </button>
        )}

        <p className={styles.note}>
          {kind === "logins"
            ? t("ID в журнале условный, имён и контактов нет. Пять неверных паролей подряд блокируют вход на 15 минут.")
            : t("В журнале нет диагнозов, названий препаратов и текстов записей: только тип действия и тип объекта. Любое событие можно найти по ID и времени.")}{" "}
          {t("CSV содержит те же столбцы, что и таблица, с учётом выбранных фильтров.")}
        </p>
      </section>
    </div>
  );
}

function capital(text: string): string {
  return text[0].toUpperCase() + text.slice(1);
}
