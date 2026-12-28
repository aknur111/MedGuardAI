"use client";

import { useT } from "@/lib/i18n";
import styles from "./login.module.css";

export default function LoginSlogan() {
  const t = useT();
  return (
    <h1 className={styles.slogan}>
      {t("Проверяем")}
      <span className={styles.sloganAccent}>{t("всё сразу")}</span>
    </h1>
  );
}
