"use client";

import { UploadIcon } from "@/components/icons";
import type { PatientListItem } from "@/lib/patients";
import { appendWord, composeNote, NOTE_LIMIT, type RecordFields } from "@/lib/visits";
import PatientPicker from "./PatientPicker";
import styles from "./Visit.module.css";

const COMPLAINTS = [
  "Кашель", "Температура", "Боль в горле", "Насморк", "Головная боль", "Слабость", "Боль в груди",
  "Одышка", "Тошнота", "Боль в животе", "Головокружение", "Сыпь", "Боль в спине", "Изжога",
];
const DIAGNOSES = [
  "ОРВИ", "Острый тонзиллит", "Острый бронхит", "Пневмония", "Грипп", "Гастрит", "Гипертония",
  "Цистит", "Боль в пояснице", "Аллергический ринит",
];

// Prototype page 5: the doctor writes the visit; MedGuard reads the text afterwards.
export default function RecordStep({
  fields,
  onFields,
  patient,
  preferredId,
  onPatient,
  busy,
  error,
  onAnalyse,
  canReturn,
  onReturn,
}: {
  fields: RecordFields;
  onFields: (fields: RecordFields) => void;
  patient: PatientListItem | null;
  preferredId: number | null;
  onPatient: (patient: PatientListItem) => void;
  busy: string | null;
  error: string | null;
  onAnalyse: () => void;
  canReturn: boolean;
  onReturn: () => void;
}) {
  const note = composeNote(fields);
  const tooLong = note.length > NOTE_LIMIT;
  const set = (key: keyof RecordFields) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    onFields({ ...fields, [key]: event.target.value });

  return (
    <section className={styles.card} aria-labelledby="record-title" aria-busy={busy !== null}>
      <div className={styles.cardHead}>
        <h1 id="record-title" className={styles.title}>
          Запись приёма
        </h1>
        <span className={styles.hint}>Пишите как удобно, MedGuard разберёт текст</span>
      </div>

      <PatientPicker patient={patient} preferredId={preferredId} onChange={onPatient} locked={busy !== null} />

      <fieldset className={styles.group} disabled={busy !== null}>
        <legend className={styles.label}>Жалобы пациента</legend>
        <div className={styles.chips}>
          {COMPLAINTS.map((word) => (
            <button key={word} type="button" className={styles.chip} onClick={() => onFields({ ...fields, complaints: appendWord(fields.complaints, word) })}>
              {word}
            </button>
          ))}
        </div>
        <textarea
          className={styles.textarea}
          rows={3}
          aria-label="Жалобы"
          placeholder="Что беспокоит, с какого дня, что принимал(а) сам(а), как менялось состояние"
          value={fields.complaints}
          onChange={set("complaints")}
        />
      </fieldset>

      <fieldset className={styles.group} disabled={busy !== null}>
        <legend className={styles.label}>Осмотр и показатели</legend>
        <div className={styles.vitals}>
          <input className={styles.input} aria-label="Температура, °C" placeholder="Температура, °C" inputMode="decimal" value={fields.temperature} onChange={set("temperature")} />
          <input className={styles.input} aria-label="Давление" placeholder="Давление" value={fields.pressure} onChange={set("pressure")} />
          <input className={styles.input} aria-label="Пульс" placeholder="Пульс" inputMode="numeric" value={fields.pulse} onChange={set("pulse")} />
          <input className={styles.input} aria-label="Сатурация, %" placeholder="Сатурация, %" inputMode="numeric" value={fields.saturation} onChange={set("saturation")} />
        </div>
        <textarea
          className={styles.textarea}
          rows={2}
          aria-label="Осмотр"
          placeholder="Осмотр: зев, лимфоузлы, хрипы, живот и другое"
          value={fields.exam}
          onChange={set("exam")}
        />
      </fieldset>

      <fieldset className={styles.group} disabled={busy !== null}>
        <legend className={styles.label}>Диагноз</legend>
        <input
          className={styles.input}
          aria-label="Диагноз"
          placeholder="Напишите диагноз, код МКБ-10 можно не указывать"
          value={fields.diagnosis}
          onChange={set("diagnosis")}
        />
        <div className={styles.chips}>
          {DIAGNOSES.map((word) => (
            <button key={word} type="button" className={styles.chip} onClick={() => onFields({ ...fields, diagnosis: appendWord(fields.diagnosis, word) })}>
              {word}
            </button>
          ))}
        </div>
      </fieldset>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      <div className={styles.footer}>
        <p className={styles.footNote}>
          Запись приёма сохранится. В историю пациента попадёт только то, что вы подтвердите.
          <span className={tooLong ? styles.counterOver : styles.counter}>
            {" "}
            {note.length} / {NOTE_LIMIT}
          </span>
        </p>
        <div className={styles.footerButtons}>
          {canReturn && (
            <button type="button" className={styles.secondary} onClick={onReturn} disabled={busy !== null}>
              К находкам
            </button>
          )}
          <button
            type="button"
            className={styles.primary}
            onClick={onAnalyse}
            disabled={busy !== null || !patient || !note || tooLong}
          >
            <UploadIcon size={18} />
            {busy ?? "Разобрать запись"}
          </button>
        </div>
      </div>

      {busy === "Разбираем…" && (
        <div className={styles.overlay} role="status">
          <span className={styles.spinner} aria-hidden="true" />
          <strong>MedGuard разбирает запись</strong>
          <span>Модель работает на сервере клиники, обычно это 5–10 секунд.</span>
        </div>
      )}
    </section>
  );
}
