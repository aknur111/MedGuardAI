import Screen, { Card } from "@/components/Screen";
import styles from "@/components/Screen.module.css";

export default function DoctorVisit() {
  return (
    <Screen title="Запись приёма" task="MED-35 и MED-36">
      <Card>
        <p className={styles.muted}>
          Здесь врач запишет жалобы и назначения, подтвердит найденные данные и увидит результат проверки.
        </p>
      </Card>
    </Screen>
  );
}
