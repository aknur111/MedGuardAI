import Screen, { Table } from "@/components/Screen";
import { MOCK_PATIENTS } from "@/lib/mock";

export default function DoctorPatients() {
  return (
    <Screen title="Пациенты" task="MED-27">
      <Table
        head={["Пациент", "Возраст", "Заметка", "Статус"]}
        rows={MOCK_PATIENTS.map((p) => [p.name, p.age, p.note, p.status])}
      />
    </Screen>
  );
}
