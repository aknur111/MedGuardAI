import Screen, { Card } from "@/components/Screen";
import styles from "@/components/Screen.module.css";

export default function PatientBooking() {
  return (
    <Screen title="Записаться на приём" task="MED-48">
      <Card>
        <p className={styles.muted}>Здесь пациент выберет клинику, врача и свободное время.</p>
      </Card>
    </Screen>
  );
}
