"use client";

import styles from "./Screen.module.css";
import { useT } from "@/lib/i18n";

// The frame of a screen that later tasks fill in: a title, a note on which task
// builds it, and fake data so that the navigation can be tried.
export default function Screen({
  title,
  task,
  children,
}: {
  title: string;
  task?: string;
  children?: React.ReactNode;
}) {
  const t = useT();
  return (
    <section className={styles.screen}>
      <div className={styles.head}>
        <h1 className={styles.title}>{title}</h1>
        {task && <span className={styles.task}>{t("Экран делается в")} {task}</span>}
      </div>
      {children}
    </section>
  );
}

export function Card({ children }: { children: React.ReactNode }) {
  return <div className={styles.card}>{children}</div>;
}

export function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <div className={styles.card}>
      <table className={styles.table}>
        <thead>
          <tr>
            {head.map((cell) => (
              <th key={cell}>{cell}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {row.map((cell, column) => (
                <td key={column}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
