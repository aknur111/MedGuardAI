import Screen, { Table } from "@/components/Screen";

export default function PatientMedicines() {
  return (
    <Screen title="Мои лекарства" task="MED-48">
      <Table
        head={["Время", "Препарат", "Как принимать"]}
        rows={[
          ["08:00", "Омепразол 20 мг", "за 30 минут до еды"],
          ["14:30", "Парацетамол 500 мг", "после еды"],
          ["22:00", "Цетиризин 10 мг", "перед сном"],
        ]}
      />
    </Screen>
  );
}
