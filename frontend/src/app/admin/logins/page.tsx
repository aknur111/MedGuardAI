import Screen, { Table } from "@/components/Screen";

export default function AdminLogins() {
  return (
    <Screen title="Журнал входов" task="MED-49">
      <Table
        head={["Время", "Пользователь", "Роль", "Результат"]}
        rows={[
          ["21.10.2026 14:40", "U-1037", "Пациент", "успешно"],
          ["21.10.2026 14:15", "U-1148", "Врач", "успешно"],
          ["21.10.2026 13:56", "—", "—", "неверный пароль"],
        ]}
      />
    </Screen>
  );
}
