// Fake data for working on the screens without the backend (NEXT_PUBLIC_USE_MOCKS).
// All names and records are invented.

import type { PatientListItem, PatientPreview } from "./patients";
import type { Role } from "./roles";

export const MOCK_USERS: Record<Role, { login: string; displayName: string; title: string }> = {
  doctor: { login: "a.serikkyzy", displayName: "Айнур Серікқызы", title: "Терапевт" },
  patient: { login: "a.tleubaeva", displayName: "Аружан Тлеубаева", title: "Пациент" },
  administrator: { login: "admin", displayName: "Администратор", title: "Демо-клиника № 1" },
};

// The fake data describe one working day; ages and "next in" are counted from it.
export const MOCK_TODAY = "2026-10-21";
export const MOCK_NOW = "09:18";

export type MockPatient = PatientListItem & PatientPreview;

export const MOCK_PATIENTS: MockPatient[] = [
  {
    id: 1,
    full_name: "Аружан Тлеубаева",
    birth_date: "2006-03-14",
    sex: "f",
    status: "risk",
    next_appointment: "2026-10-21T09:30:00",
    reason: "острый синусит",
    allergies: ["пенициллин (крапивница, 2013)"],
    chronic: ["гастрит K29.5", "аллергический ринит J30.4"],
    medicines: ["ибупрофен по требованию", "цетиризин", "омепразол"],
    lastVisit: "5 апреля 2026",
    note: "Две зоны риска: пенициллины и НПВС. Для антибиотика подойдут азитромицин и доксициклин.",
  },
  {
    id: 2,
    full_name: "Данияр Касенов",
    birth_date: "1982-07-02",
    sex: "m",
    status: "to_check",
    next_appointment: "2026-10-21T10:15:00",
    reason: "гипертензия, контроль",
    allergies: [],
    chronic: ["артериальная гипертензия I10"],
    medicines: ["лизиноприл 10 мг", "амлодипин 5 мг"],
    lastVisit: "12 сентября 2026",
    note: "Пациент сам добавил в историю приём БАДа — нужно подтвердить.",
  },
  {
    id: 3,
    full_name: "Евелина Петрова",
    birth_date: "2007-01-20",
    sex: "f",
    status: "normal",
    next_appointment: "2026-10-21T11:00:00",
    reason: "профосмотр",
    allergies: [],
    chronic: [],
    medicines: [],
    lastVisit: null,
    note: null,
  },
  {
    id: 4,
    full_name: "Марат Жумабеков",
    birth_date: "1974-05-11",
    sex: "m",
    status: "to_check",
    next_appointment: "2026-10-21T11:45:00",
    reason: "диабет 2 типа",
    allergies: ["сульфаниламиды"],
    chronic: ["сахарный диабет 2 типа E11"],
    medicines: ["метформин 1000 мг"],
    lastVisit: "30 июля 2026",
    note: "Предупреждение уровня «проверить» по дозе метформина ещё не разобрано.",
  },
  {
    id: 5,
    full_name: "Санжар Оспанов",
    birth_date: "2005-02-08",
    sex: "m",
    status: "normal",
    next_appointment: "2026-10-21T14:00:00",
    reason: "травма голеностопа",
    allergies: [],
    chronic: [],
    medicines: ["диклофенак гель"],
    lastVisit: "2 октября 2026",
    note: null,
  },
  {
    id: 6,
    full_name: "Айгерим Нуриева",
    birth_date: "2007-09-30",
    sex: "f",
    status: "normal",
    next_appointment: "2026-10-21T15:30:00",
    reason: "новый пациент",
    allergies: [],
    chronic: [],
    medicines: [],
    lastVisit: null,
    note: null,
  },
  {
    id: 7,
    full_name: "Тимур Беков",
    birth_date: "1979-06-17",
    sex: "m",
    status: "to_check",
    next_appointment: null,
    reason: "бронхиальная астма",
    allergies: ["аспирин"],
    chronic: ["бронхиальная астма J45"],
    medicines: ["сальбутамол по требованию", "будесонид"],
    lastVisit: "18 августа 2026",
    note: null,
  },
  {
    id: 8,
    full_name: "Алия Сатпаева",
    birth_date: "2003-04-25",
    sex: "f",
    status: "normal",
    next_appointment: null,
    reason: "гастрит",
    allergies: [],
    chronic: ["гастрит K29.5"],
    medicines: ["омепразол"],
    lastVisit: "1 октября 2026",
    note: null,
  },
  {
    id: 9,
    full_name: "Ёлдыз Каримова",
    birth_date: "1990-12-03",
    sex: "f",
    status: "risk",
    next_appointment: null,
    reason: "беременность, 2 триместр",
    allergies: [],
    chronic: [],
    medicines: ["фолиевая кислота", "ибупрофен (сама)"],
    lastVisit: "9 октября 2026",
    note: "Принятый врачом критический риск: НПВС во время беременности.",
  },
];

// The doctor's day (FR-12): booked slots, sorted by time.
export const MOCK_DAY: { time: string; patientId: number; kind: string }[] = [
  { time: "09:30", patientId: 1, kind: "осмотр" },
  { time: "10:15", patientId: 2, kind: "контроль" },
  { time: "11:00", patientId: 3, kind: "профосмотр" },
  { time: "11:45", patientId: 4, kind: "рецепт" },
  { time: "14:00", patientId: 5, kind: "контроль" },
  { time: "15:30", patientId: 6, kind: "новый" },
  { time: "16:15", patientId: 8, kind: "анализы" },
  { time: "17:00", patientId: 7, kind: "рецепт" },
  { time: "17:45", patientId: 9, kind: "контроль" },
  { time: "18:30", patientId: 2, kind: "анализы" },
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
