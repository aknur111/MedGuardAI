"use client";

import { useEffect, useRef, useState } from "react";
import { SearchIcon } from "@/components/icons";
import { api, ApiError } from "@/lib/api";
import { proposalError, type DrugOut, type ProposalDraft } from "@/lib/prescriptions";
import styles from "./Check.module.css";
import { tr, useT } from "@/lib/i18n";

const INTAKE = ["", "до еды", "во время еды", "после еды", "натощак", "перед сном"];
const EMPTY: ProposalDraft = { dose: "", times: "1", days: "5", intake: "" };

// FR-20 and FR-21: find a medicine by any of its names, enter the regimen and check it.
export default function DrugSearch({
  busy,
  onCheck,
  onClose,
}: {
  busy: boolean;
  onCheck: (drug: DrugOut, draft: ProposalDraft) => void;
  onClose: () => void;
}) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<DrugOut[]>([]);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drug, setDrug] = useState<DrugOut | null>(null);
  const [draft, setDraft] = useState<ProposalDraft>(EMPTY);
  const [formError, setFormError] = useState<string | null>(null);
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (drug) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      api
        .searchDrugs(query)
        .then((items) => {
          if (cancelled) return;
          setResults(items);
          setSearched(true);
          setError(null);
        })
        .catch((caught) => !cancelled && setError(caught instanceof ApiError ? caught.message : tr("Поиск не ответил")));
    }, 180);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, drug]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const set = (key: keyof ProposalDraft) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setDraft({ ...draft, [key]: event.target.value });

  return (
    <div className={styles.searchPanel} ref={panel} role="dialog" aria-modal="false" aria-label={t("Найти препарат")}>
      {!drug ? (
        <>
          <label className={styles.searchField}>
            <SearchIcon size={18} />
            <span className="visually-hidden">{t("Название препарата")}</span>
            <input
              autoFocus
              placeholder={t("Бренд или действующее вещество: Нурофен, амоксициллин…")}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          {error && <p className={styles.errorText}>{error}</p>}
          <ul className={styles.results}>
            {results.map((item) => (
              <li key={item.id}>
                <button type="button" className={styles.result} onClick={() => setDrug(item)}>
                  <span className={styles.resultName}>{item.name}</span>
                  {item.matched.toLowerCase() !== item.name.toLowerCase() && (
                    <span className={styles.resultMatched}>{item.matched}</span>
                  )}
                  <span className={styles.resultMeta}>
                    {item.ingredient}
                    {item.drug_class && ` · ${item.drug_class}`}
                    {item.brands.length > 0 && ` · ${item.brands.slice(0, 3).join(", ")}`}
                  </span>
                </button>
              </li>
            ))}
            {searched && !error && results.length === 0 && (
              <li className={styles.muted}>{t("Не нашли. Такого препарата нет в справочнике MedGuard.")}</li>
            )}
          </ul>
        </>
      ) : (
        <form
          className={styles.proposal}
          onSubmit={(event) => {
            event.preventDefault();
            const problem = proposalError(draft);
            setFormError(problem);
            if (!problem) onCheck(drug, draft);
          }}
        >
          <div className={styles.proposalHead}>
            <strong>{drug.name}</strong>
            <span className={styles.resultMeta}>
              {drug.ingredient}
              {drug.drug_class && ` · ${drug.drug_class}`}
            </span>
            <button type="button" className={styles.link} onClick={() => setDrug(null)}>
              {t("Другой препарат")}
            </button>
          </div>
          <div className={styles.proposalRow}>
            <label className={styles.field}>
              <span>{t("Доза, мг")}</span>
              <input className={styles.input} inputMode="decimal" value={draft.dose} onChange={set("dose")} autoFocus />
            </label>
            <label className={styles.field}>
              <span>{t("Раз в день")}</span>
              <input className={styles.input} inputMode="numeric" value={draft.times} onChange={set("times")} />
            </label>
            <label className={styles.field}>
              <span>{t("Дней")}</span>
              <input className={styles.input} inputMode="numeric" value={draft.days} onChange={set("days")} />
            </label>
            <label className={`${styles.field} ${styles.grow}`}>
              <span>{t("Условия приёма")}</span>
              <select className={styles.input} value={draft.intake} onChange={set("intake")}>
                {INTAKE.map((value) => (
                  <option key={value} value={value}>
                    {value ? t(value) : t("не указаны")}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {formError && (
            <p className={styles.errorText} role="alert">
              {formError}
            </p>
          )}
          <div className={styles.proposalButtons}>
            <button type="button" className={styles.ghost} onClick={onClose}>
              {t("Отмена")}
            </button>
            <button type="submit" className={styles.primarySmall} disabled={busy}>
              {busy ? t("Проверяем…") : t("Проверить")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
