import Screen, { Table } from "@/components/Screen";
import { MOCK_APPOINTMENTS } from "@/lib/mock";

export default function PatientAppointments() {
  return (
    <Screen title="Мои записи" task="MED-48">
      <Table
        head={["Дата", "Время", "Врач", "Специальность"]}
        rows={MOCK_APPOINTMENTS.map((a) => [a.date, a.time, a.doctor, a.specialty])}
      />
    </Screen>
  );
}
