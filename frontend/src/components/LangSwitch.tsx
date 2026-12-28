"use client";

import { useEffect } from "react";
import { setLang, useLang, useT, type Lang } from "@/lib/i18n";
import styles from "./LangSwitch.module.css";

// RU / EN in the header (FR-46). The page changes in place, so typed text stays.
export default function LangSwitch() {
  const lang = useLang();
  const t = useT();

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const options: { value: Lang; label: string; name: string }[] = [
    { value: "ru", label: "RU", name: "Русский" },
    { value: "en", label: "EN", name: "English" },
  ];

  return (
    <div className={styles.switch} role="group" aria-label={t("Язык интерфейса")}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          lang={o.value}
          className={`${styles.option} ${lang === o.value ? styles.on : ""}`}
          aria-pressed={lang === o.value}
          title={o.name}
          onClick={() => setLang(o.value)}
        >
          {o.label}
          <span className="visually-hidden"> {o.name}</span>
        </button>
      ))}
    </div>
  );
}
