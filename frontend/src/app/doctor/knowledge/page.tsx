"use client";

import Screen, { Card } from "@/components/Screen";
import styles from "@/components/Screen.module.css";
import { useT } from "@/lib/i18n";

export default function DoctorKnowledge() {
  const t = useT();
  return (
    <Screen title={t("База знаний")}>
      <Card>
        <p className={styles.muted}>{t("Здесь будут справки по препаратам и их взаимодействиям.")}</p>
      </Card>
    </Screen>
  );
}
