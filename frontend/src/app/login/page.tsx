import type { Metadata } from "next";
import Logo from "@/components/Logo";
import LoginForm from "./LoginForm";
import styles from "./login.module.css";
import LangSwitch from "@/components/LangSwitch";
import LoginSlogan from "./LoginHero";

export const metadata: Metadata = { title: "Вход — MedGuard" };

// Prototype page 1: the hero on the left, the sign-in card with the role choice on the right.
export default function LoginPage() {
  return (
    <main className={styles.page}>
      <section className={styles.hero}>
        <Logo />
        <LoginSlogan />
        <svg className={styles.pulse} aria-hidden="true" viewBox="0 0 600 80" preserveAspectRatio="none">
          <path d="M0 40h150l8-6 8 6h50l8 30 10-66 10 50 8-14h120l10-6 10 6h70l8 26 10-56 10 44 8-14H600" />
        </svg>
        <div className={styles.dots} aria-hidden="true">
          <span />
          <span />
          <span />
          <span />
          <span className={styles.dotActive} />
        </div>
      </section>

      <section className={styles.cardWrap}>
        <div className={styles.lang}>
          <LangSwitch />
        </div>
        <LoginForm />
      </section>
    </main>
  );
}
