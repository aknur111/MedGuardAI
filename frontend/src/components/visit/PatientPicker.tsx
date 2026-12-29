"use client";

import { useEffect, useState } from "react";
import Avatar from "@/components/Avatar";
import { api, ApiError, USE_MOCKS } from "@/lib/api";
import type { PatientListItem } from "@/lib/patients";

// Namesakes are common; the birth date tells them apart.
function born(birthDate: string) {
  const [y, m, d] = birthDate.split("-");
  return `${d}.${m}.${y}`;
}
import styles from "./Visit.module.css";
import { tr, useT } from "@/lib/i18n";

// The patient of the visit: preselected from the home or patient list, or found here.
export default function PatientPicker({
  patient,
  preferredId,
  onChange,
  locked,
}: {
  patient: PatientListItem | null;
  preferredId: number | null;
  onChange: (patient: PatientListItem) => void;
  locked: boolean;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<PatientListItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  // Pick the patient chosen on another screen, if the API knows them.
  useEffect(() => {
    if (patient) return;
    let cancelled = false;
    api
      .listPatients("")
      .then(({ items }) => {
        if (cancelled) return;
        const preferred = items.find((item) => item.id === preferredId);
        if (preferred) return onChange(preferred);
        if (preferredId === null || USE_MOCKS) return setOpen(true);
        // Chosen on another screen but not on the first page of the list: open that
        // very patient by id rather than someone else.
        return api.patient(preferredId).then((p) => {
          if (cancelled) return;
          onChange({ id: p.id, full_name: p.full_name, birth_date: p.birth_date, sex: p.sex as "f" | "m", status: "normal", next_appointment: null });
        });
      })
      .catch(() => !cancelled && setOpen(true));
    return () => {
      cancelled = true;
    };
  }, [patient, preferredId, onChange]);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      api
        .listPatients(query)
        .then(({ items }) => {
          if (cancelled) return;
          setResults(items.slice(0, 8));
          setError(null);
        })
        .catch((caught) => !cancelled && setError(caught instanceof ApiError ? caught.message : tr("Не удалось загрузить пациентов")));
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [open, query]);

  return (
    <div className={styles.picker}>
      {patient && !open ? (
        <div className={styles.pickerChosen}>
          <Avatar name={patient.full_name} />
          <span className={styles.pickerName}>{patient.full_name}</span>
          <span className={styles.pickerBorn}>{born(patient.birth_date)}</span>
          {!locked && (
            <button type="button" className={styles.link} onClick={() => setOpen(true)}>
              {t("Сменить")}
            </button>
          )}
        </div>
      ) : (
        <div className={styles.pickerSearch}>
          <label className={styles.label} htmlFor="visit-patient">
            {t("Пациент")}
          </label>
          <input
            id="visit-patient"
            className={styles.input}
            placeholder={t("Начните вводить имя")}
            value={query}
            autoComplete="off"
            onChange={(event) => setQuery(event.target.value)}
          />
          {error && <p className={styles.errorText}>{error}</p>}
          <ul className={styles.pickerList}>
            {results.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  className={styles.pickerItem}
                  onClick={() => {
                    onChange(item);
                    setOpen(false);
                    setQuery("");
                  }}
                >
                  <Avatar name={item.full_name} />
                  {item.full_name}
                  <span className={styles.pickerBorn}>{born(item.birth_date)}</span>
                </button>
              </li>
            ))}
            {!error && results.length === 0 && <li className={styles.muted}>{t("Никого не нашли")}</li>}
          </ul>
          {patient && (
            <button type="button" className={styles.link} onClick={() => setOpen(false)}>
              {t("Отмена")}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
