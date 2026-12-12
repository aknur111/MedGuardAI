import Screen, { Table } from "@/components/Screen";

export default function AdminEvents() {
  return (
    <Screen title="Журнал событий" task="MED-49">
      <Table
        head={["Время", "Роль", "Действие", "Объект"]}
        rows={[
          ["21.10.2026 14:36", "Врач", "Проверка назначения", "Назначение"],
          ["21.10.2026 14:20", "Врач", "Обновлены слоты", "Расписание"],
          ["21.10.2026 13:58", "Пациент", "Вход", "Сессия"],
        ]}
      />
    </Screen>
  );
}
