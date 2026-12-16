import Screen, { Card } from "@/components/Screen";
import styles from "@/components/Screen.module.css";

export default function DoctorKnowledge() {
  return (
    <Screen title="База знаний">
      <Card>
        <p className={styles.muted}>Здесь будут справки по препаратам и их взаимодействиям.</p>
      </Card>
    </Screen>
  );
}
