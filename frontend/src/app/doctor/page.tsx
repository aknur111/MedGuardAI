import Screen, { Table } from "@/components/Screen";
import { MOCK_DAY } from "@/lib/mock";

export default function DoctorHome() {
  return (
    <Screen title="Добрый день" task="MED-27">
      <Table head={["Время", "Пациент", "Причина"]} rows={MOCK_DAY.map((v) => [v.time, v.patient, v.reason])} />
    </Screen>
  );
}
