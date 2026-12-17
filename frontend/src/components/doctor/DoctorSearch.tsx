"use client";

import { usePathname, useRouter } from "next/navigation";
import { SearchIcon } from "@/components/icons";
import { useDoctor } from "./DoctorContext";
import styles from "./DoctorSearch.module.css";

const PATIENTS = "/doctor/patients";

// The search in the header filters the patient list as one types (FR-13); on
// another screen, Enter opens the patient list with the query.
export default function DoctorSearch() {
  const { query, setQuery } = useDoctor();
  const pathname = usePathname();
  const router = useRouter();
  const onList = pathname === PATIENTS;

  return (
    <form
      role="search"
      className={styles.search}
      onSubmit={(event) => {
        event.preventDefault();
        if (!onList) router.push(PATIENTS);
      }}
    >
      <SearchIcon size={18} />
      <label className="visually-hidden" htmlFor="doctor-search">
        Найти пациента
      </label>
      <input
        id="doctor-search"
        type="search"
        placeholder={onList ? "Найти пациента" : "Найти пациента или препарат"}
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        autoComplete="off"
      />
    </form>
  );
}
