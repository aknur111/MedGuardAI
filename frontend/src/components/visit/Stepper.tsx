import { CheckIcon } from "@/components/icons";
import styles from "./Visit.module.css";

const STEPS = ["Запись", "Подтверждение", "Проверка"];

export default function Stepper({ step }: { step: 1 | 2 | 3 }) {
  return (
    <ol className={styles.stepper} aria-label="Шаги приёма">
      {STEPS.map((label, index) => {
        const number = index + 1;
        const state = number < step ? "done" : number === step ? "current" : "next";
        return (
          <li key={label} className={`${styles.step} ${styles[`step_${state}`]}`} aria-current={state === "current" ? "step" : undefined}>
            <span className={styles.stepDot}>{state === "done" ? <CheckIcon size={14} /> : number}</span>
            {label}
          </li>
        );
      })}
    </ol>
  );
}
