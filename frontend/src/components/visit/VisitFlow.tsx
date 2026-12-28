"use client";

import { useCallback, useState } from "react";
import { useDoctor } from "@/components/doctor/DoctorContext";
import { api, ApiError } from "@/lib/api";
import type { PatientListItem } from "@/lib/patients";
import {
  composeNote,
  EMPTY_RECORD,
  toEntities,
  type Decision,
  type Draft,
  type EntitiesOut,
  type ExtractionOut,
  type RecordFields,
} from "@/lib/visits";
import ConfirmStep from "./ConfirmStep";
import DoneStep from "./DoneStep";
import HistoryPanel from "./HistoryPanel";
import RecordStep from "./RecordStep";
import styles from "./Visit.module.css";
import { useT, tr } from "@/lib/i18n";

type Step = "record" | "confirm" | "done";

function message(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.status === 403) return tr("Нет доступа к этому пациенту или приёму.");
    if (error.status === 422) return tr("Сервер не принял данные: {0}", error.message);
    return error.message;
  }
  return fallback;
}

// The visit flow of FR-16 and FR-18: write the note, let the model suggest
// entities, decide on each one, and only then store them.
export default function VisitFlow() {
  const t = useT();
  const { selectedId, setSelectedId } = useDoctor();
  const [step, setStep] = useState<Step>("record");
  const [patient, setPatient] = useState<PatientListItem | null>(null);
  const [fields, setFields] = useState<RecordFields>(EMPTY_RECORD);
  const [visit, setVisit] = useState<{ id: number; note: string } | null>(null);
  const [extraction, setExtraction] = useState<ExtractionOut | null>(null);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [manual, setManual] = useState<Draft[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [result, setResult] = useState<EntitiesOut | null>(null);

  const note = composeNote(fields);
  // Findings belong to the text they were made from.
  const extractedFor = extraction && visit ? visit.note : null;

  const choosePatient = useCallback(
    (next: PatientListItem) => {
      if (patient && patient.id !== next.id) {
        // A visit belongs to one patient; a new patient starts a new visit.
        setVisit(null);
        setExtraction(null);
        setDecisions([]);
        setManual([]);
      }
      setPatient(next);
      setSelectedId(next.id);
    },
    [patient, setSelectedId],
  );

  // force: the note was changed elsewhere (409); store the text on screen as the
  // newest version, so that what is analysed is what the doctor sees.
  async function analyse(force = false) {
    if (!patient || !note) return;
    setError(null);
    try {
      setBusy(t("Сохраняем…"));
      let current = visit;
      if (!current) {
        const created = await api.createVisit(patient.id, note);
        current = { id: created.id, note: created.note };
      } else if (force || current.note !== note) {
        const updated = await api.addVersion(current.id, note);
        current = { id: updated.id, note: updated.note };
      }
      setVisit(current);
      setBusy(t("Разбираем…"));
      const found = await api.extract(current.id);
      setExtraction(found);
      setDecisions(found.suggestions.map(() => ({ state: "pending" })));
      setManual([]);
      setStale(false);
      setStep("confirm");
    } catch (caught) {
      setError(message(caught, t("Не удалось сохранить и разобрать запись. Попробуйте ещё раз.")));
    } finally {
      setBusy(null);
    }
  }

  async function submit() {
    if (!visit || !extraction) return;
    setError(null);
    let entities;
    try {
      entities = toEntities(extraction.suggestions, decisions, manual);
    } catch {
      setError(t("Сначала решите судьбу каждой находки."));
      return;
    }
    if (entities.length === 0) {
      setResult({ saved: [], already_in_history: [], rejected: 0 });
      setStep("done");
      return;
    }
    try {
      setBusy(t("Сохраняем…"));
      setResult(await api.decideEntities(visit.id, entities));
      setStep("done");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        setStale(true);
        setError(null);
      } else {
        setError(message(caught, t("Не удалось сохранить решения. Попробуйте ещё раз.")));
      }
    } finally {
      setBusy(null);
    }
  }

  function restart() {
    setStep("record");
    setFields(EMPTY_RECORD);
    setVisit(null);
    setExtraction(null);
    setDecisions([]);
    setManual([]);
    setResult(null);
    setError(null);
    setStale(false);
  }

  if (step === "confirm" && extraction && visit) {
    return (
      <ConfirmStep
        note={visit.note}
        extraction={extraction}
        decisions={decisions}
        onDecide={(index, decision) => setDecisions((all) => all.map((d, i) => (i === index ? decision : d)))}
        manual={manual}
        onManual={setManual}
        busy={busy}
        error={error}
        stale={stale}
        onBack={() => {
          setError(null);
          setStep("record");
        }}
        onReanalyse={() => analyse(true)}
        onSubmit={submit}
      />
    );
  }

  if (step === "done" && result && patient && visit) {
    return <DoneStep patient={patient} visitId={visit.id} result={result} onRestart={restart} />;
  }

  return (
    <div className={styles.recordLayout}>
      <RecordStep
        fields={fields}
        onFields={setFields}
        patient={patient}
        preferredId={selectedId}
        onPatient={choosePatient}
        busy={busy}
        error={error}
        onAnalyse={() => analyse()}
        canReturn={extractedFor !== null && extractedFor === note && !stale}
        onReturn={() => setStep("confirm")}
      />
      <HistoryPanel patientId={patient?.id ?? null} />
    </div>
  );
}
