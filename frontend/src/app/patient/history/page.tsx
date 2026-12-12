import Screen, { Table } from "@/components/Screen";

export default function PatientHistory() {
  return (
    <Screen title="Моя история" task="MED-48">
      <Table
        head={["Раздел", "Запись", "Год"]}
        rows={[
          ["Хроническое", "Гастрит, K29.5", "2020"],
          ["Аллергия", "Пенициллин", "2012"],
          ["Принимаю сейчас", "Ибупрофен 400 мг", "—"],
        ]}
      />
    </Screen>
  );
}
