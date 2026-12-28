import { STATUS_LABEL, type PatientStatus } from "@/lib/patients";
import styles from "./StatusPill.module.css";

export default function StatusPill({ status }: { status: PatientStatus }) {
  return <span className={`${styles.pill} ${styles[status]}`}>{STATUS_LABEL[status]}</span>;
}
