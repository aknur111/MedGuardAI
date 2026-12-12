"use client";

import Link from "next/link";
import { useState } from "react";
import Avatar from "@/components/Avatar";
import { ArrowRightIcon, BookmarkIcon } from "@/components/icons";
import StatusPill from "@/components/StatusPill";
import { MOCK_PATIENTS, MOCK_TODAY, type MockPatient } from "@/lib/mock";
import { filterPatients, STATUS_FILTERS, timeOf, type PatientStatus } from "@/lib/patients";
import { ageText, shortName } from "@/lib/text";
import { useDoctor } from "./DoctorContext";
import styles from "./PatientList.module.css";

// FR-13: the doctor's patients with search by name (in the header) and a status filter.
export default function PatientList() {
  const { query, setQuery, selectedId, setSelectedId } = useDoctor();
  const [status, setStatus] = useState<PatientStatus | "all">("all");

  const patients = filterPatients(MOCK_PATIENTS, query, status);
  // The preview shows the chosen patient if the filter keeps them, else the first one.
  const selected = patients.find((patient) => patient.id === selectedId) ?? patients[0] ?? null;

  return (
    <div className={styles.page}>
      <h1 className={styles.title}>Пациенты</h1>

      <div className={styles.columns}>
        <section className={styles.listCard} aria-label="Список пациентов">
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
              {patients.length} из {MOCK_PATIENTS.length}
            </span>
          </div>

          <div className={styles.head} aria-hidden="true">
            <span />
            <span>Пациент</span>
            <span>Запись</span>
            <span className={styles.center}>Статус</span>
          </div>

          {patients.length > 0 ? (
            <ul className={styles.rows}>
              {patients.map((patient) => (
                <li key={patient.id}>
                  <button
                    type="button"
                    className={`${styles.row} ${selected?.id === patient.id ? styles.rowActive : ""}`}
                    aria-pressed={selected?.id === patient.id}
                    onClick={() => setSelectedId(patient.id)}
                  >
                    <Avatar name={patient.full_name} tone={selected?.id === patient.id ? "strong" : "soft"} />
                    <span className={styles.who}>
                      <span className={styles.name}>{shortName(patient.full_name)}</span>
                      <span className={styles.meta}>
                        {ageText(patient.birth_date, MOCK_TODAY)} · {patient.reason}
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
          )}
        </section>

        <aside className={styles.preview} aria-label="Карточка пациента">
          {selected ? <Preview patient={selected} /> : <p className={styles.previewEmpty}>Выберите пациента.</p>}
        </aside>
      </div>
    </div>
  );
}

function Preview({ patient }: { patient: MockPatient }) {
  const { setSelectedId } = useDoctor();
  return (
    <>
      <div className={styles.previewHead}>
        <Avatar name={patient.full_name} size="lg" tone="strong" />
        <div>
          <h2 className={styles.previewName}>{patient.full_name}</h2>
          <p className={styles.meta}>
            {ageText(patient.birth_date, MOCK_TODAY)} · {patient.reason}
          </p>
        </div>
      </div>
      <div>
        <StatusPill status={patient.status} />
      </div>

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
