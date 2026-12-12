"use client";

import { createContext, useContext, useState } from "react";

// State the doctor's screens share: the search in the header and the patient
// chosen on the home screen, so that the patient list opens with it selected.
type DoctorState = {
  query: string;
  setQuery: (query: string) => void;
  selectedId: number | null;
  setSelectedId: (id: number | null) => void;
};

const DoctorContext = createContext<DoctorState | null>(null);

export function DoctorProvider({ children }: { children: React.ReactNode }) {
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  return (
    <DoctorContext.Provider value={{ query, setQuery, selectedId, setSelectedId }}>
      {children}
    </DoctorContext.Provider>
  );
}

export function useDoctor(): DoctorState {
  const state = useContext(DoctorContext);
  if (!state) throw new Error("useDoctor needs a DoctorProvider above it");
  return state;
}
