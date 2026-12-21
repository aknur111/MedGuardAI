"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import Avatar from "@/components/Avatar";
import { ArrowRightIcon, BookmarkIcon } from "@/components/icons";
import StatusPill from "@/components/StatusPill";
import { ApiError } from "@/lib/api";
import { loadPatients, loadPreview, useToday, type PatientRow, type Preview } from "@/lib/doctorData";
import { STATUS_FILTERS, timeOf, type PatientStatus } from "@/lib/patients";
import { ageText, shortName } from "@/lib/text";
import { useDoctor } from "./DoctorContext";
import styles from "./PatientList.module.css";

function message(error: unknown) {
  return error instanceof ApiError ? error.message : "Не удалось загрузить пациентов";
}

// FR-13: the doctor's patients with search by name (in the header) and a status filter.
// In API mode the list, the search and the filter come from GET /patients.
export default function PatientList() {
  const { query, setQuery, selectedId, setSelectedId } = useDoctor();
  const [status, setStatus] = useState<PatientStatus | "all">("all");
  const [list, setList] = useState<{ key: string; total: number; items: PatientRow[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ id: number; data: Preview | null; error?: string } | null>(null);
  const key = `${status}|${query}`;

  // A new search or filter shows its first patient; the choice from another screen
  // (a click on the day, «Начать приём») holds only until the doctor changes them.
  const firstKey = useRef(key);
  useEffect(() => {
    if (key !== firstKey.current) setSelectedId(null);
  }, [key, setSelectedId]);

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      loadPatients(query, status)
        .then((result) => {
          if (cancelled) return;
          setList({ key, ...result });
          setError(null);
        })
        .catch((caught) => !cancelled && setError(message(caught)));
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [key, query, status]);

  const patients = list?.items ?? [];
  // The chosen patient stays in the preview even when the current page does not show them.
  const previewId = selectedId ?? patients[0]?.id ?? null;

  useEffect(() => {
    if (previewId === null) return;
    let cancelled = false;
    loadPreview(previewId)
      .then((data) => !cancelled && setPreview({ id: previewId, data }))
      .catch((caught) => !cancelled && setPreview({ id: previewId, data: null, error: message(caught) }));
    return () => {
      cancelled = true;
    };
  }, [previewId]);

  const shown = preview && preview.id === previewId ? preview : null;
  const today = useToday();

  return (
    <div className={styles.page}>
      <h1 className={styles.title}>Пациенты</h1>

      <div className={styles.columns}>
        <section className={styles.listCard} aria-label="Список пациентов" aria-busy={!list || list.key !== key}>
          <div className={styles.filters} role="group" aria-label="Статус">
            {STATUS_FILTERS.map((filter) => (
              <button
                key={filter.value}
                type="button"
                className={`${styles.filter} ${status === filter.value ? styles.filterActive : ""}`}
                aria-pressed={status === filter.value}
                onClick={() => setStatus(filter.value)}
              >
                {filter.label}
              </button>
            ))}
            <span className={styles.count} aria-live="polite">
              {list ? `найдено ${list.total}` : "загружаем…"}
            </span>
          </div>

          <div className={styles.head} aria-hidden="true">
            <span />
            <span>Пациент</span>
            <span>Запись</span>
            <span className={styles.center}>Статус</span>
          </div>

          {error && <p className={styles.errorText}>{error}</p>}

          {patients.length > 0 ? (
            <ul className={styles.rows}>
              {patients.map((patient) => (
                <li key={patient.id}>
                  <button
                    type="button"
                    className={`${styles.row} ${previewId === patient.id ? styles.rowActive : ""}`}
                    aria-pressed={previewId === patient.id}
                    onClick={() => setSelectedId(patient.id)}
                  >
                    <Avatar name={patient.full_name} tone={previewId === patient.id ? "strong" : "soft"} />
                    <span className={styles.who}>
                      <span className={styles.name}>{shortName(patient.full_name)}</span>
                      <span className={styles.meta}>
                        {today && ageText(patient.birth_date, today)}
                        {patient.reason && ` · ${patient.reason}`}
                      </span>
                    </span>
                    <span className={styles.time}>{timeOf(patient.next_appointment)}</span>
                    <span className={styles.center}>
                      <StatusPill status={patient.status} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            list &&
            !error && (
              <div className={styles.empty}>
                <p>Никого не нашли{query.trim() && ` по запросу «${query.trim()}»`}.</p>
                <button
                  type="button"
                  className={styles.reset}
                  onClick={() => {
                    setQuery("");
                    setStatus("all");
                  }}
                >
                  Сбросить поиск и фильтр
                </button>
              </div>
            )
          )}
        </section>

        <aside className={styles.preview} aria-label="Карточка пациента">
          {shown?.data ? (
            <PreviewCard patient={shown.data} status={patients.find((p) => p.id === shown.id)?.status ?? null} today={today} />
          ) : shown?.error ? (
            <p className={styles.errorText}>{shown.error}</p>
          ) : (
            <p className={styles.previewEmpty}>{previewId === null ? "Выберите пациента." : "Загружаем карточку…"}</p>
          )}
        </aside>
      </div>
    </div>
  );
}

function PreviewCard({ patient, status, today }: { patient: Preview; status: PatientStatus | null; today: string | null }) {
  const { setSelectedId } = useDoctor();
  const meta = [patient.birth_date && today && ageText(patient.birth_date, today), patient.reason].filter(Boolean).join(" · ");
  return (
    <>
      <div className={styles.previewHead}>
        <Avatar name={patient.full_name} size="lg" tone="strong" />
        <div>
          <h2 className={styles.previewName}>{patient.full_name}</h2>
          {meta && <p className={styles.meta}>{meta}</p>}
        </div>
      </div>
      {status && (
        <div>
          <StatusPill status={status} />
        </div>
      )}

      <dl className={styles.sections}>
        <Section label="Аллергии" items={patient.allergies} empty="не отмечены" danger />
        <Section label="Хронические" items={patient.chronic} empty="нет" />
        <Section label="Принимает" items={patient.medicines} empty="ничего" />
        <Section label="Последний визит" items={patient.lastVisit ? [patient.lastVisit] : []} empty="первый визит" />
      </dl>

      {patient.note && <p className={styles.note}>{patient.note}</p>}

      <div className={styles.actions}>
        <button type="button" className={styles.dark} disabled title="Карта пациента появится в следующих задачах">
          <BookmarkIcon size={18} />
          Открыть карту
        </button>
        <Link href="/doctor/visit" className={styles.primary} onClick={() => setSelectedId(patient.id)}>
          Начать приём
          <ArrowRightIcon size={18} />
        </Link>
      </div>
    </>
  );
}

function Section({ label, items, empty, danger }: { label: string; items: string[]; empty: string; danger?: boolean }) {
  return (
    <div>
      <dt className={styles.sectionLabel}>{label}</dt>
      <dd className={`${styles.sectionValue} ${danger && items.length ? styles.danger : ""}`}>
        {items.length ? items.join(", ") : empty}
      </dd>
    </div>
  );
}
