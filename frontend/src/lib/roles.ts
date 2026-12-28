import { labels } from "./i18n";
// The three roles of FR-01 and what each of them sees in the navigation.
// The values match the Role enum of the backend (backend/app/models.py).

export type Role = "doctor" | "patient" | "administrator";

export const ROLES: Role[] = ["doctor", "patient", "administrator"];

export type NavItem = { href: string; label: string };

type RoleConfig = {
  label: string;
  home: string;
  nav: NavItem[];
};

export const ROLE_CONFIG: Record<Role, RoleConfig> = labels({
  doctor: {
    label: "Врач",
    home: "/doctor",
    nav: [
      { href: "/doctor", label: "Главная" },
      { href: "/doctor/patients", label: "Пациенты" },
      { href: "/doctor/visit", label: "Приём" },
      { href: "/doctor/prescriptions", label: "Рецепты" },
      { href: "/doctor/schedule", label: "Расписание" },
    ],
  },
  patient: {
    label: "Пациент",
    home: "/patient",
    nav: [
      { href: "/patient", label: "Мои записи" },
      { href: "/patient/booking", label: "Записаться" },
      { href: "/patient/history", label: "Моя история" },
      { href: "/patient/medicines", label: "Лекарства" },
    ],
  },
  administrator: {
    label: "Администратор",
    home: "/admin",
    nav: [
      { href: "/admin", label: "Обзор" },
      { href: "/admin/logins", label: "Журнал входов" },
      { href: "/admin/events", label: "Журнал событий" },
    ],
  },
});

export function isRole(value: unknown): value is Role {
  return typeof value === "string" && (ROLES as string[]).includes(value);
}
