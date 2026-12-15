"use client";

import { useRouter } from "next/navigation";
import { useDoctor } from "@/components/doctor/DoctorContext";
import type { PatientListItem } from "@/lib/patients";
import type { EntitiesOut, EntryOut } from "@/lib/visits";
import Stepper from "./Stepper";
import styles from "./Visit.module.css";

const KIND: Record<EntryOut["kind"], string> = {
  condition: "Диагноз",
  past_illness: "Перенесённое",
  medication: "Препарат",
  allergy: "Аллергия",
  note: "Осмотр",
};

function Entries({ title, entries }: { title: string; entries: EntryOut[] }) {
  if (entries.length === 0) return null;
  return (
    <div>
      <h2 className={styles.doneSub}>{title}</h2>
      <ul className={styles.doneList}>
        {entries.map((entry) => (
          <li key={entry.id}>
            <strong>{KIND[entry.kind]}:</strong> {entry.title}
            {entry.details && `, ${entry.details}`}
            {entry.code && <span className={styles.code}> {entry.code}</span>}
            {!entry.mapped && <span className={styles.badgeWarn}>не распознан</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

// The end of the visit record; «Проверить назначение» opens the check (MED-36).
export default function DoneStep({
  patient,
  visitId,
  result,
  onRestart,
}: {
  patient: PatientListItem;
  visitId: number;
  result: EntitiesOut;
  onRestart: () => void;
}) {
  const router = useRouter();
  const { setVisit, setChecks } = useDoctor();
  return (
    <section className={`${styles.card} ${styles.done}`} aria-labelledby="done-title">
      <Stepper step={3} />
      <h1 id="done-title" className={styles.title}>
        Приём сохранён
      </h1>
      <p className={styles.doneLead}>
        {patient.full_name}: в историю добавлено {result.saved.length}, уже было {result.already_in_history.length},
        убрано {result.rejected}. В проверку попадёт только подтверждённое.
      </p>
      <Entries title="Добавлено в историю" entries={result.saved} />
      <Entries title="Уже было в истории" entries={result.already_in_history} />
      <div className={styles.doneButtons}>
        <button type="button" className={styles.secondary} onClick={onRestart}>
          Новый приём
        </button>
        <button
          type="button"
          className={styles.primary}
          onClick={() => {
            setVisit({ id: visitId, patient });
            setChecks(() => []);
            router.push("/doctor/prescriptions");
          }}
        >
          Проверить назначение
        </button>
      </div>
    </section>
  );
}
