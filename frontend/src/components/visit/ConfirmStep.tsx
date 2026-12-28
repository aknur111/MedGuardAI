"use client";

import { useState } from "react";
import { PlusIcon } from "@/components/icons";
import {
  allDecided,
  extractedKindOf,
  highlight,
  KIND_LABEL,
  type Decision,
  type Draft,
  type ExtractedKind,
  type ExtractionOut,
} from "@/lib/visits";
import EntityCard from "./EntityCard";
import EntityForm from "./EntityForm";
import Stepper from "./Stepper";
import styles from "./Visit.module.css";
import { useT } from "@/lib/i18n";

const LEGEND: ExtractedKind[] = ["condition", "medication", "allergy", "observation"];
const EMPTY_DRAFT: Draft = { kind: "medication", title: "", details: "", code: "" };

// Prototype page 6: every finding is confirmed, changed or removed before anything is saved.
export default function ConfirmStep({
  note,
  extraction,
  decisions,
  onDecide,
  manual,
  onManual,
  busy,
  error,
  stale,
  onBack,
  onReanalyse,
  onSubmit,
}: {
  note: string;
  extraction: ExtractionOut;
  decisions: Decision[];
  onDecide: (index: number, decision: Decision) => void;
  manual: Draft[];
  onManual: (manual: Draft[]) => void;
  busy: string | null;
  error: string | null;
  stale: boolean;
  onBack: () => void;
  onReanalyse: () => void;
  onSubmit: () => void;
}) {
  const t = useT();
  const [adding, setAdding] = useState(false);
  const suggestions = extraction.suggestions;
  const decided = decisions.filter((decision) => decision.state !== "pending").length;
  const ready = allDecided(decisions) && !adding && !stale;
  const segments = highlight(note, [
    // A removed finding is no longer marked in the text.
    ...suggestions.filter((_, i) => decisions[i]?.state !== "reject").map((s) => ({ text: s.text, kind: s.kind })),
    ...manual.map((m) => ({ text: m.title, kind: extractedKindOf(m.kind) })),
  ]);
  const nothing = suggestions.length === 0 && manual.length === 0;

  return (
    <div className={styles.confirm}>
      <section className={styles.card} aria-labelledby="found-in-text">
        <Stepper step={2} />
        <h1 id="found-in-text" className={styles.title}>
          {t("Что мы нашли")}
        </h1>
        <div className={styles.noteBox}>
          <p className={styles.noteText}>
            {segments.map((segment, index) =>
              segment.kind ? (
                <mark key={index} className={`${styles.mark} ${styles[`m_${segment.kind}`]}`}>
                  {segment.text}
                </mark>
              ) : (
                <span key={index}>{segment.text}</span>
              ),
            )}
          </p>
        </div>

        {extraction.negated.length > 0 && (
          <p className={styles.negated}>
            <strong>{t("Не используется:")}</strong> {extraction.negated.join("; ")} {t("— отрицание в тексте.")}
          </p>
        )}

        <div>
          <span className={styles.label}>{t("Типы находок")}</span>
          <div className={styles.legend}>
            {LEGEND.map((kind) => (
              <span key={kind} className={styles.legendItem}>
                <span className={`${styles.legendDot} ${styles[`dot_${kind}`]}`} />
                {KIND_LABEL[kind][0].toUpperCase() + KIND_LABEL[kind].slice(1)}
              </span>
            ))}
          </div>
        </div>

        <div className={styles.footerLeft}>
          <button type="button" className={styles.secondary} onClick={onBack} disabled={busy !== null}>
            {t("Вернуться к записи")}
          </button>
        </div>
      </section>

      <div className={styles.side}>
        <section className={styles.listCard} aria-labelledby="found-count">
          <div className={styles.listHead}>
            <h2 id="found-count" className={styles.listTitle}>
              {t("Найдено:")} {suggestions.length}
            </h2>
            {suggestions.length > 0 && (
              <button
                type="button"
                className={styles.ghostStrong}
                disabled={busy !== null || stale}
                onClick={() => decisions.forEach((d, i) => d.state === "pending" && onDecide(i, { state: "confirm" }))}
              >
                {t("Подтвердить все")}
              </button>
            )}
          </div>

          {!extraction.available && (
            <p className={styles.warnBox} role="status" title={extraction.error ?? undefined}>
              {t("Модель разбора текста сейчас недоступна. Добавьте находки вручную — запись приёма уже сохранена.")}
            </p>
          )}
          {extraction.available && suggestions.length === 0 && (
            <p className={styles.muted}>{t("В тексте не нашлось диагнозов, препаратов, аллергий и данных осмотра.")}</p>
          )}

          <ul className={styles.entities}>
            {suggestions.map((suggestion, index) => (
              <EntityCard
                key={suggestion.id}
                suggestion={suggestion}
                decision={decisions[index]}
                onDecide={(decision) => onDecide(index, decision)}
              />
            ))}
            {manual.map((draft, index) => (
              <li key={`manual-${index}`} className={`${styles.entity} ${styles[`k_${extractedKindOf(draft.kind)}`]}`}>
                <div className={styles.entityMain}>
                  <div className={styles.entityText}>
                    <span className={styles.kindLabel}>{KIND_LABEL[extractedKindOf(draft.kind)]}</span>
                    <span className={styles.entityTitle}>
                      {draft.title}
                      {draft.details && <span className={styles.entityDetails}> {draft.details}</span>}
                    </span>
                    <span className={styles.entitySub}>{t("Добавлено врачом вручную")}</span>
                  </div>
                  <div className={styles.entityDone}>
                    <button type="button" className={styles.link} onClick={() => onManual(manual.filter((_, i) => i !== index))}>
                      {t("Удалить")}
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>

          {adding ? (
            <EntityForm
              initial={EMPTY_DRAFT}
              submitLabel={t("Добавить")}
              onCancel={() => setAdding(false)}
              onSubmit={(draft) => {
                onManual([...manual, draft]);
                setAdding(false);
              }}
            />
          ) : (
            <button type="button" className={styles.addButton} onClick={() => setAdding(true)} disabled={busy !== null || stale}>
              <PlusIcon size={16} />
              {t("Добавить вручную")}
            </button>
          )}
        </section>

        <section className={styles.submitCard}>
          {stale ? (
            <>
              <p className={styles.submitText}>{t("Текст записи изменился после разбора. Разберите его заново.")}</p>
              <button type="button" className={styles.primary} onClick={onReanalyse} disabled={busy !== null}>
                {t("Разобрать заново")}
              </button>
            </>
          ) : (
            <>
              <p className={styles.submitText}>
                {nothing
                  ? t("Находок нет. Можно сохранить приём без записей в историю.")
                  : t("Решено {0} из {1}. {2}", decided, suggestions.length, ready ? "Подтверждённое попадёт в историю и в проверку." : "Подтвердите, измените или уберите каждую находку.")}
              </p>
              <button type="button" className={styles.primary} onClick={onSubmit} disabled={!ready || busy !== null}>
                {busy ?? t("Подтвердить и проверить")}
              </button>
            </>
          )}
          {error && (
            <p className={styles.errorText} role="alert">
              {error}
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
