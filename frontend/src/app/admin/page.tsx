import Screen, { Card } from "@/components/Screen";
import styles from "@/components/Screen.module.css";
import { MOCK_ADMIN_STATS } from "@/lib/mock";

export default function AdminOverview() {
  return (
    <Screen title="Обзор использования" task="MED-49">
      <div className={styles.grid}>
        {MOCK_ADMIN_STATS.map((stat) => (
          <Card key={stat.label}>
            <div className={styles.stat}>
              <span className={styles.statValue}>{stat.value}</span>
              <span className={styles.statLabel}>{stat.label}</span>
            </div>
          </Card>
        ))}
      </div>
    </Screen>
  );
}
