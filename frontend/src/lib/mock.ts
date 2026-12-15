// Fake data for working on the screens without the backend (NEXT_PUBLIC_USE_MOCKS).
// All names are invented.

import type { Role } from "./roles";

export const MOCK_USERS: Record<Role, { login: string; displayName: string; title: string }> = {
  doctor: { login: "a.serikkyzy", displayName: "Айнур Серікқызы", title: "Терапевт" },
  patient: { login: "a.tleubaeva", displayName: "Аружан Тлеубаева", title: "Пациент" },
  administrator: { login: "admin", displayName: "Администратор", title: "Демо-клиника № 1" },
};

export const MOCK_DAY = [
  { time: "17:30", patient: "Бекзат Т.", reason: "новый" },
  { time: "17:45", patient: "Салтанат Е.", reason: "рецепт" },
  { time: "18:00", patient: "Ержан М.", reason: "контроль" },
  { time: "18:15", patient: "Камила Р.", reason: "осмотр" },
];

export const MOCK_PATIENTS = [
  { name: "Аружан Т.", age: 34, note: "Аллергия на пенициллин", status: "Сегодня" },
  { name: "Данияр К.", age: 52, note: "Гипертензия", status: "Повторный" },
  { name: "Светлана П.", age: 67, note: "Сахарный диабет 2 типа", status: "Сегодня" },
  { name: "Марат Ж.", age: 41, note: "Без хронических", status: "Новый" },
];

export const MOCK_APPOINTMENTS = [
  { date: "26 октября", doctor: "Айнур Серікқызы", specialty: "Терапевт", time: "10:30" },
  { date: "29 октября", doctor: "Мадина Касымова", specialty: "Кардиолог", time: "12:00" },
];

export const MOCK_ADMIN_STATS = [
  { label: "Клиник", value: 4 },
  { label: "Врачей", value: 18 },
  { label: "Пациентов", value: 312 },
  { label: "Входов сегодня", value: 87 },
];
