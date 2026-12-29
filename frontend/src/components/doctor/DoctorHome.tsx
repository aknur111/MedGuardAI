"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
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
import { ApiError } from "@/lib/api";
import { dateText, loadDay, loadPreview, useToday, type Day, type Preview } from "@/lib/doctorData";
import { UNKNOWN, useSession } from "@/lib/session";
import { ageText, minutesWord, shortName } from "@/lib/text";
import { useDoctor } from "./DoctorContext";
import styles from "./DoctorHome.module.css";
import { tr, useT } from "@/lib/i18n";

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

export default function DoctorHome() {
  const t = useT();
  const state = useSession();
  const router = useRouter();
  const { setSelectedId } = useDoctor();
  const [offset, setOffset] = useState(0);
  const [day, setDay] = useState<Day | null>(null);
  const [dayError, setDayError] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const today = useToday();

  // The day comes from the same source as the patients it opens: fake data in demo
  // mode, GET /appointments in API mode.
  useEffect(() => {
    let cancelled = false;
    loadDay()
      .then((loaded) => !cancelled && setDay(loaded))
      .catch((caught) => !cancelled && setDayError(caught instanceof ApiError ? caught.message : tr("Не удалось загрузить приёмы")));
    return () => {
      cancelled = true;
    };
  }, []);

  const firstName = state === UNKNOWN || !state ? "" : state.displayName.split(/\s+/)[0];
  const daySlots = day?.slots ?? [];
  const next = day ? (daySlots.find((slot) => slot.time >= day.now) ?? null) : null;
  const waitMinutes = next && day?.isToday ? minutesBetween(day.now, next.time) : 0;
  const slots = daySlots.slice(offset, offset + VISIBLE_SLOTS);
  const nextId = next?.patientId ?? null;

  useEffect(() => {
    if (nextId === null) return;
    let cancelled = false;
    loadPreview(nextId)
      .then((loaded) => !cancelled && setPreview(loaded))
      .catch(() => !cancelled && setPreview(null));
    return () => {
      cancelled = true;
    };
  }, [nextId]);

  const nextPatient = preview && preview.id === nextId ? preview : null;
  const kindOf = (time: string, patientId: number) => daySlots.find((s) => s.time === time && s.patientId === patientId)?.kind;

  // FR-12: one click on an appointment opens the patient.
  function openPatient(id: number) {
    setSelectedId(id);
    router.push("/doctor/patients");
  }

  return (
    <div className={styles.home}>
      <h1 className={styles.greeting}>{t("Добрый день")}{firstName && `, ${firstName}`}</h1>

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
                {!day?.isToday
                  ? t("Следующий приём {0}", dateText(day!.date))
                  : waitMinutes > 0
                    ? t("Следующий через {0} {1}", waitMinutes, minutesWord(waitMinutes))
                    : t("Следующий сейчас")}
              </span>
              <div className={styles.who}>
                <Avatar name={nextPatient.full_name} size="xl" tone="strong" />
                <div>
                  <h2 id="next-title" className={styles.whoName}>
                    {shortName(nextPatient.full_name)}
                  </h2>
                  <p className={styles.whoMeta}>
                    {nextPatient.birth_date && today && `${ageText(nextPatient.birth_date, today)} · `}
                    {next.time}
                  </p>
                </div>
              </div>
              <dl className={styles.facts}>
                <Fact icon={<AlertTriangleIcon size={16} />} tone="danger" label={t("Аллергия")} value={nextPatient.allergies[0] ?? t("нет")} />
                <Fact icon={<HeartIcon size={16} />} tone="caution" label={t("Хроническое")} value={nextPatient.chronic[0] ?? t("нет")} />
                <Fact icon={<PillIcon size={16} />} tone="ok" label={t("Принимает")} value={nextPatient.medicines[0] ?? t("ничего")} />
                <Fact icon={<BookmarkIcon size={16} />} tone="info" label={t("Визит")} value={nextPatient.lastVisit ?? t("первый")} />
              </dl>
              <div className={styles.actions}>
                <button type="button" className={styles.secondary} onClick={() => openPatient(nextPatient.id)}>
                  <BookmarkIcon size={18} />
                  {t("Открыть карту")}
                </button>
                <Link href="/doctor/visit" className={styles.primary} onClick={() => setSelectedId(nextPatient.id)}>
                  {t("Начать приём")}
                  <ArrowRightIcon size={18} />
                </Link>
              </div>
            </>
          ) : (
            <p className={styles.empty}>
              {dayError ?? (!day ? t("Загружаем приёмы…") : next ? t("Загружаем карточку пациента…") : t("Ближайшую неделю приёмов нет."))}
            </p>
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
            <span className={styles.moduleTitle}>{t(module.title)}</span>
            <span className={styles.moduleText}>{t(module.text)}</span>
          </Link>
        ))}
      </div>

      <section className={styles.day} aria-labelledby="day-title">
        <h2 id="day-title" className={styles.dayTitle}>
          {t("День по часам")}{day && !day.isToday && ` · ${dateText(day.date)}`}
        </h2>
        <div className={styles.timeline}>
          <button
            type="button"
            className={styles.pager}
            onClick={() => setOffset((value) => Math.max(0, value - VISIBLE_SLOTS / 2))}
            disabled={offset === 0}
            aria-label={t("Раньше")}
          >
            <ChevronLeftIcon size={20} />
          </button>
          <ol className={styles.slots}>
            {slots.map((slot) => {
              const past = day?.isToday === true && slot.time < day.now;
              const isNext = slot === next;
              return (
                <li key={`${slot.time}-${slot.patientId}`} className={styles.slotItem}>
                  <svg className={styles.pulse} viewBox="0 0 160 80" preserveAspectRatio="none" aria-hidden="true">
                    <path d="M0 52h18c6 0 8-6 14-6s8 6 14 6h70l6 10 10-56 10 64 6-18h12" />
                  </svg>
                  <button
                    type="button"
                    className={`${styles.slot} ${past ? styles.past : ""} ${isNext ? styles.current : ""}`}
                    onClick={() => openPatient(slot.patientId)}
                  >
                    <span className={styles.slotTime}>{slot.time}</span>
                    <span className={styles.slotDot} />
                    <span className={styles.slotName}>{shortName(slot.patient)}</span>
                    <span className={styles.slotKind}>{kindOf(slot.time, slot.patientId) ?? t("приём")}</span>
                    <span className="visually-hidden">{t(". Открыть пациента")}</span>
                  </button>
                </li>
              );
            })}
          </ol>
          <button
            type="button"
            className={styles.pager}
            onClick={() => setOffset((value) => Math.min(Math.max(0, daySlots.length - VISIBLE_SLOTS), value + VISIBLE_SLOTS / 2))}
            disabled={offset + VISIBLE_SLOTS >= daySlots.length}
            aria-label={t("Позже")}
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
