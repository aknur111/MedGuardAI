"use client";

import { createContext, useContext, useState } from "react";
import type { PatientListItem } from "@/lib/patients";
import type { Checked } from "@/lib/prescriptions";
import type { ScheduleOut } from "@/lib/schedules";

// State the doctor's screens share while the doctor moves between them: the search in
// the header, the chosen patient, the visit just recorded and the medicines checked.
type DoctorState = {
  query: string;
  setQuery: (query: string) => void;
  selectedId: number | null;
  setSelectedId: (id: number | null) => void;
  visit: { id: number; patient: PatientListItem } | null;
  setVisit: (visit: { id: number; patient: PatientListItem } | null) => void;
  checks: Checked[];
  setChecks: (update: (checks: Checked[]) => Checked[]) => void;
  // The patient of the check screen, whose medicines a schedule is made of.
  checkPatient: PatientListItem | null;
  setCheckPatient: (patient: PatientListItem | null) => void;
  schedule: ScheduleOut | null;
  setSchedule: (schedule: ScheduleOut | null) => void;
};

const DoctorContext = createContext<DoctorState | null>(null);

export function DoctorProvider({ children }: { children: React.ReactNode }) {
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [visit, setVisit] = useState<DoctorState["visit"]>(null);
  const [checks, setChecksState] = useState<Checked[]>([]);
  const [schedule, setSchedule] = useState<ScheduleOut | null>(null);
  const [checkPatient, setCheckPatient] = useState<PatientListItem | null>(null);
  return (
    <DoctorContext.Provider
      value={{ query, setQuery, selectedId, setSelectedId, visit, setVisit, checks, setChecks: setChecksState, schedule, setSchedule, checkPatient, setCheckPatient }}
    >
      {children}
    </DoctorContext.Provider>
  );
}

export function useDoctor(): DoctorState {
  const state = useContext(DoctorContext);
  if (!state) throw new Error("useDoctor needs a DoctorProvider above it");
  return state;
}
