import Screen, { Table } from "@/components/Screen";

export default function DoctorPrescriptions() {
  return (
    <Screen title="Рецепты">
      <Table
        head={["Дата", "Пациент", "Препарат", "Решение"]}
        rows={[
          ["21.10", "Аружан Т.", "Ибупрофен 400 мг", "Можно"],
          ["21.10", "Данияр К.", "Амоксициллин 500 мг", "С осторожностью"],
        ]}
      />
    </Screen>
  );
}
