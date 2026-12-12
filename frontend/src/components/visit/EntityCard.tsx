"use client";

import { useState } from "react";
import { detailsOf, draftOf, extractedKindOf, KIND_LABEL, type Decision, type Draft, type Suggestion } from "@/lib/visits";
import EntityForm from "./EntityForm";
import styles from "./Visit.module.css";

function subline(suggestion: Suggestion): string {
  const parts: string[] = [];
  if (suggestion.code) parts.push(`МКБ-10: ${suggestion.code}${suggestion.code_name ? ` · ${suggestion.code_name}` : ""}`);
  if (suggestion.entry_kind === "medication" || suggestion.entry_kind === "allergy") {
    if (suggestion.mapped) parts.push("сопоставлено с действующим веществом");
  }
  if (suggestion.entry_kind === "note") parts.push("данные осмотра, попадут в запись приёма");
  return parts.join(". ");
}

// One finding with the doctor's choice: correct, change or remove (FR-18).
export default function EntityCard({
  suggestion,
  decision,
  onDecide,
}: {
  suggestion: Suggestion;
  decision: Decision;
  onDecide: (decision: Decision) => void;
}) {
  const [editing, setEditing] = useState(false);
  const shown: Draft = decision.state === "edit" ? decision.draft : draftOf(suggestion);
  const kind = extractedKindOf(shown.kind);
  const details = decision.state === "edit" ? decision.draft.details : detailsOf(suggestion);
  const unmapped = !suggestion.mapped && (suggestion.entry_kind === "medication" || suggestion.entry_kind === "allergy");

  return (
    <li className={`${styles.entity} ${styles[`k_${kind}`]} ${decision.state === "reject" ? styles.rejected : ""}`}>
      <div className={styles.entityMain}>
        <div className={styles.entityText}>
          <span className={styles.kindLabel}>{KIND_LABEL[kind]}</span>
          <span className={styles.entityTitle}>
            {shown.title}
            {details && <span className={styles.entityDetails}> {details}</span>}
          </span>
          {decision.state === "edit" ? (
            <span className={styles.entitySub}>Изменено врачом{shown.code && ` · МКБ-10: ${shown.code.toUpperCase()}`}</span>
          ) : (
            subline(suggestion) && <span className={styles.entitySub}>{subline(suggestion)}</span>
          )}
          {unmapped && decision.state !== "reject" && (
            <span className={styles.badgeWarn}>не распознан — проверьте название</span>
          )}
        </div>

        {decision.state === "pending" && !editing && (
          <div className={styles.entityButtons}>
            <button type="button" className={styles.yes} onClick={() => onDecide({ state: "confirm" })}>
              Верно
            </button>
            <button type="button" className={styles.ghost} onClick={() => setEditing(true)}>
              Изменить
            </button>
            <button type="button" className={styles.ghost} onClick={() => onDecide({ state: "reject" })}>
              Убрать
            </button>
          </div>
        )}
        {decision.state !== "pending" && !editing && (
          <div className={styles.entityDone}>
            <span className={styles[`done_${decision.state}`]}>
              {decision.state === "confirm" ? "✓ верно" : decision.state === "edit" ? "✓ изменено" : "убрано"}
            </span>
            <button type="button" className={styles.link} onClick={() => onDecide({ state: "pending" })}>
              Отменить
            </button>
          </div>
        )}
      </div>

      {editing && (
        <EntityForm
          initial={shown}
          submitLabel="Сохранить"
          warnRename={suggestion.entry_kind === "medication" ? suggestion.text : undefined}
          onCancel={() => setEditing(false)}
          onSubmit={(draft) => {
            onDecide({ state: "edit", draft });
            setEditing(false);
          }}
        />
      )}
    </li>
  );
}
