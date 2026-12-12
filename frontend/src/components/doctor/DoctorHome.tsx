"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import Avatar from "@/components/Avatar";
import {
  AlertTriangleIcon,
  ArrowRightIcon,
  BookmarkIcon,
  BookOpenIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ClipboardIcon,
  HeartIcon,
  HeartPulseIcon,
  PillIcon,
  StethoscopeIcon,
} from "@/components/icons";
import { MOCK_DAY, MOCK_NOW, MOCK_PATIENTS, MOCK_TODAY } from "@/lib/mock";
import { UNKNOWN, useSession } from "@/lib/session";
import { ageText, minutesWord, shortName } from "@/lib/text";
import { useDoctor } from "./DoctorContext";
import styles from "./DoctorHome.module.css";

const MODULES = [
  { href: "/doctor/visit", title: "Приём", text: "проверка назначений", tone: "blue", icon: <StethoscopeIcon size={30} /> },
  { href: "/doctor/patients", title: "Пациенты", text: "картотека и история", tone: "rose", icon: <HeartPulseIcon size={30} /> },
  { href: "/doctor/prescriptions", title: "Рецепты", text: "выписанные назначения", tone: "amber", icon: <ClipboardIcon size={30} /> },
  { href: "/doctor/knowledge", title: "База знаний", text: "препараты и правила", tone: "teal", icon: <BookOpenIcon size={30} /> },
] as const;

const VISIBLE_SLOTS = 8;

function minutesBetween(from: string, to: string) {
  const [fh, fm] = from.split(":").map(Number);
  const [th, tm] = to.split(":").map(Number);
  return th * 60 + tm - (fh * 60 + fm);
}

function patientById(id: number) {
  return MOCK_PATIENTS.find((patient) => patient.id === id);
}

export default function DoctorHome() {
  const state = useSession();
  const router = useRouter();
  const { setSelectedId } = useDoctor();
  const [offset, setOffset] = useState(0);

  const firstName = state === UNKNOWN || !state ? "" : state.displayName.split(/\s+/)[0];
  const nextIndex = MOCK_DAY.findIndex((slot) => slot.time >= MOCK_NOW);
  const next = nextIndex >= 0 ? MOCK_DAY[nextIndex] : null;
  const nextPatient = next ? patientById(next.patientId) : undefined;
  const waitMinutes = next ? minutesBetween(MOCK_NOW, next.time) : 0;
  const slots = MOCK_DAY.slice(offset, offset + VISIBLE_SLOTS);

  // FR-12: one click on an appointment opens the patient.
  function openPatient(id: number) {
    setSelectedId(id);
    router.push("/doctor/patients");
  }

  return (
    <div className={styles.home}>
      <h1 className={styles.greeting}>Добрый день{firstName && `, ${firstName}`}</h1>

      <div className={styles.top}>
        <section className={styles.next} aria-labelledby="next-title">
          <svg className={styles.shield} viewBox="0 0 120 140" aria-hidden="true">
            <path d="M60 6l50 20v40c0 33-21 57-50 68C31 123 10 99 10 66V26z" />
            <path d="M60 46v44M38 68h44" />
          </svg>
          {next && nextPatient ? (
            <>
              <span className={styles.soon}>
                <span className={styles.soonDot} />
                {waitMinutes > 0 ? `Следующий через ${waitMinutes} ${minutesWord(waitMinutes)}` : "Следующий сейчас"}
              </span>
              <div className={styles.who}>
                <Avatar name={nextPatient.full_name} size="xl" tone="strong" />
                <div>
                  <h2 id="next-title" className={styles.whoName}>
                    {shortName(nextPatient.full_name)}
                  </h2>
                  <p className={styles.whoMeta}>
                    {ageText(nextPatient.birth_date, MOCK_TODAY)} · {next.time}
                  </p>
                </div>
              </div>
              <dl className={styles.facts}>
                <Fact icon={<AlertTriangleIcon size={16} />} tone="danger" label="Аллергия" value={nextPatient.allergies[0] ?? "нет"} />
                <Fact icon={<HeartIcon size={16} />} tone="caution" label="Хроническое" value={nextPatient.chronic[0] ?? "нет"} />
                <Fact icon={<PillIcon size={16} />} tone="ok" label="Принимает" value={nextPatient.medicines[0] ?? "ничего"} />
                <Fact icon={<BookmarkIcon size={16} />} tone="info" label="Визит" value={nextPatient.lastVisit ?? "первый"} />
              </dl>
              <div className={styles.actions}>
                <button type="button" className={styles.secondary} onClick={() => openPatient(nextPatient.id)}>
                  <BookmarkIcon size={18} />
                  Открыть карту
                </button>
                <Link href="/doctor/visit" className={styles.primary} onClick={() => setSelectedId(nextPatient.id)}>
                  Начать приём
                  <ArrowRightIcon size={18} />
                </Link>
              </div>
            </>
          ) : (
            <p className={styles.empty}>На сегодня приёмов больше нет.</p>
          )}
        </section>

        {MODULES.map((module) => (
          <Link key={module.href} href={module.href} className={`${styles.module} ${styles[module.tone]}`}>
            <span className={styles.moduleArrow} aria-hidden="true">
              <ArrowRightIcon size={16} />
            </span>
            <span className={styles.moduleHalo} aria-hidden="true">
              <span className={styles.moduleIcon}>{module.icon}</span>
            </span>
            <span className={styles.moduleTitle}>{module.title}</span>
            <span className={styles.moduleText}>{module.text}</span>
          </Link>
        ))}
      </div>

      <section className={styles.day} aria-labelledby="day-title">
        <h2 id="day-title" className={styles.dayTitle}>
          День по часам
        </h2>
        <div className={styles.timeline}>
          <button
            type="button"
            className={styles.pager}
            onClick={() => setOffset((value) => Math.max(0, value - VISIBLE_SLOTS / 2))}
            disabled={offset === 0}
            aria-label="Раньше"
          >
            <ChevronLeftIcon size={20} />
          </button>
          <ol className={styles.slots}>
            {slots.map((slot) => {
              const patient = patientById(slot.patientId);
              if (!patient) return null;
              const past = slot.time < MOCK_NOW;
              const isNext = slot === next;
              return (
                <li key={`${slot.time}-${slot.patientId}`} className={styles.slotItem}>
                  <svg className={styles.pulse} viewBox="0 0 160 80" preserveAspectRatio="none" aria-hidden="true">
                    <path d="M0 52h18c6 0 8-6 14-6s8 6 14 6h70l6 10 10-56 10 64 6-18h12" />
                  </svg>
                  <button
                    type="button"
                    className={`${styles.slot} ${past ? styles.past : ""} ${isNext ? styles.current : ""}`}
                    onClick={() => openPatient(patient.id)}
                    aria-label={`${slot.time}, ${patient.full_name}, ${slot.kind}. Открыть пациента`}
                  >
                    <span className={styles.slotTime}>{slot.time}</span>
                    <span className={styles.slotDot} />
                    <span className={styles.slotName}>{shortName(patient.full_name)}</span>
                    <span className={styles.slotKind}>{slot.kind}</span>
                  </button>
                </li>
              );
            })}
          </ol>
          <button
            type="button"
            className={styles.pager}
            onClick={() => setOffset((value) => Math.min(MOCK_DAY.length - VISIBLE_SLOTS, value + VISIBLE_SLOTS / 2))}
            disabled={offset + VISIBLE_SLOTS >= MOCK_DAY.length}
            aria-label="Позже"
          >
            <ChevronRightIcon size={20} />
          </button>
        </div>
      </section>
    </div>
  );
}

function Fact({
  icon,
  tone,
  label,
  value,
}: {
  icon: React.ReactNode;
  tone: "danger" | "caution" | "ok" | "info";
  label: string;
  value: string;
}) {
  return (
    <div className={styles.fact}>
      <span className={`${styles.factIcon} ${styles[`fact_${tone}`]}`} aria-hidden="true">
        {icon}
      </span>
      <dt className={styles.factLabel}>{label}</dt>
      <dd className={styles.factValue}>{value}</dd>
    </div>
  );
}
