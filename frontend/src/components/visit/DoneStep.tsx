"use client";

import { useRouter } from "next/navigation";
import { useDoctor } from "@/components/doctor/DoctorContext";
import type { PatientListItem } from "@/lib/patients";
import type { EntitiesOut, EntryOut } from "@/lib/visits";
import Stepper from "./Stepper";
import styles from "./Visit.module.css";
import { useT } from "@/lib/i18n";

const KIND: Record<EntryOut["kind"], string> = {
  condition: "Диагноз",
  past_illness: "Перенесённое",
  medication: "Препарат",
  allergy: "Аллергия",
  note: "Осмотр",
};

function Entries({ title, entries }: { title: string; entries: EntryOut[] }) {
  const t = useT();
  if (entries.length === 0) return null;
  return (
    <div>
      <h2 className={styles.doneSub}>{title}</h2>
      <ul className={styles.doneList}>
        {entries.map((entry) => (
          <li key={entry.id}>
            <strong>{t(KIND[entry.kind])}:</strong> {entry.title}
            {entry.details && `, ${entry.details}`}
            {entry.code && <span className={styles.code}> {entry.code}</span>}
            {!entry.mapped && <span className={styles.badgeWarn}>{t("не распознан")}</span>}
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
  const t = useT();
  const router = useRouter();
  const { setVisit, setChecks } = useDoctor();
  return (
    <section className={`${styles.card} ${styles.done}`} aria-labelledby="done-title">
      <Stepper step={3} />
      <h1 id="done-title" className={styles.title}>
        {t("Приём сохранён")}
      </h1>
      <p className={styles.doneLead}>
        {patient.full_name}{t(": в историю добавлено")} {result.saved.length}{t(", уже было")} {result.already_in_history.length}{t(", убрано")} {result.rejected}{t(". В проверку попадёт только подтверждённое.")}
      </p>
      <Entries title={t("Добавлено в историю")} entries={result.saved} />
      <Entries title={t("Уже было в истории")} entries={result.already_in_history} />
      <div className={styles.doneButtons}>
        <button type="button" className={styles.secondary} onClick={onRestart}>
          {t("Новый приём")}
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
          {t("Проверить назначение")}
        </button>
      </div>
    </section>
  );
}
