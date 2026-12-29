import type { Metadata } from "next";
import RegisterForm from "@/components/patient/RegisterForm";

export const metadata: Metadata = { title: "Создать профиль — MedGuard" };

// Prototype page 12: a new patient creates an account and a profile (FR-04).
export default function RegisterPage() {
  return <RegisterForm />;
}
