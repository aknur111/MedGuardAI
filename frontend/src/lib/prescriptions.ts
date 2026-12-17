// The safety check of a proposed medicine (FR-20 to FR-29). Types follow
// backend/app/api/prescriptions.py, drugs.py and explanations.py.

export type Level = "critical" | "review" | "informational";
export type RuleKind = "interaction" | "allergy" | "contraindication" | "duplication" | "dose";
export type DecisionAction = "accept_risk" | "change" | "cancel";

export type DrugOut = {
  id: number;
  ingredient: string;
  name: string;
  drug_class: string | null;
  matched: string;
  brands: string[];
};

export type ProposalIn = {
  drug_id: number;
  dose_mg: number;
  times_per_day: number;
  duration_days: number;
  intake_condition: string | null;
  visit_id: number | null;
};

export type DecisionOut = {
  id: number;
  alert_id: number;
  doctor_id: number;
  action: DecisionAction;
  comment: string | null;
  created_at: string;
};

export type AlertOut = {
  id: number;
  level: Level;
  kind: RuleKind;
  proposed: string;
  conflicting: string;
  mechanism: string;
  patient_factor: string;
  recommendation: string;
  source: { name: string; version: string; date: string };
  rule_code: string;
  collapsed_by_default: boolean;
  decision: DecisionOut | null;
  explanation: string | null;
  explanation_mode: string | null;
};

export type PrescriptionOut = {
  id: number;
  patient_id: number;
  drug_id: number;
  drug: string;
  dose_mg: number;
  times_per_day: number;
  duration_days: number;
  intake_condition: string | null;
  summary: "alerts" | "insufficient_data" | "no_findings" | null;
  dose_status: "within_range" | "exceeded" | "range_not_available" | null;
  gaps: string[];
  open_critical: number;
  alerts: AlertOut[];
  created_at: string;
};

// A checked medicine as the screen keeps it: with the name the doctor picked.
export type Checked = PrescriptionOut & { display: string };

export type ExplanationOut = {
  alert_id: number;
  mode: string;
  text: string;
  reason: string | null;
  model: string;
  passages: { id: number | null; ingredient: string; section: string; source: string; url: string | null; text: string }[];
  stored: boolean;
  created_at: string | null;
};

// --- Columns of the screen ---------------------------------------------------

export type Column = "ok" | "caution" | "no" | "look";

export const COLUMNS: { key: Column; title: string; hint: string }[] = [
  { key: "ok", title: "Можно", hint: "проверка не нашла препятствий" },
  { key: "caution", title: "С осторожностью", hint: "решает врач" },
  { key: "no", title: "Нельзя", hint: "не назначать" },
  { key: "look", title: "Стоит посмотреть", hint: "справочно" },
];

export const LEVEL_LABEL: Record<Level, string> = {
  critical: "нельзя",
  review: "осторожно",
  informational: "справочно",
};

export const KIND_LABEL: Record<RuleKind, string> = {
  interaction: "взаимодействие",
  allergy: "аллергия",
  contraindication: "противопоказание",
  duplication: "дублирование",
  dose: "доза",
};

// The column of a checked medicine: its worst alert decides (FR-27). Without critical
// or review alerts it is "can be prescribed" only when nothing was missing: a check
// with gaps (insufficient data) is never shown as safe, whatever the summary says.
export function columnOf(prescription: PrescriptionOut): Column {
  const levels = prescription.alerts.map((alert) => alert.level);
  if (levels.includes("critical")) return "no";
  if (levels.includes("review")) return "caution";
  if (prescription.summary === "insufficient_data" || prescription.gaps.length > 0) return "look";
  return "ok";
}

// How an explanation was made (MED-33): checked text of the model, or the rule text
// because the model was not available.
export function explanationModeText(mode: string | null): string {
  if (mode === "generated") return "Объяснение модели, проверено по источникам";
  if (mode === "fallback") return "Модель недоступна — показан текст правила";
  return "Объяснение";
}

// Alerts the doctor still has to answer: critical and review ones without a decision.
export function openAlerts(prescription: PrescriptionOut): AlertOut[] {
  return prescription.alerts.filter((alert) => alert.level !== "informational" && alert.decision === null);
}

export function mainAlerts(prescription: PrescriptionOut): AlertOut[] {
  return prescription.alerts.filter((alert) => alert.level !== "informational");
}

export function infoAlerts(prescriptions: PrescriptionOut[]): AlertOut[] {
  return prescriptions.flatMap((p) => p.alerts.filter((alert) => alert.level === "informational"));
}

export type Outcome = "open" | "accepted" | "cancelled" | "clear";

// What became of a medicine after the doctor's decisions.
export function outcomeOf(prescription: PrescriptionOut): Outcome {
  const main = mainAlerts(prescription);
  if (main.length === 0) return "clear";
  if (main.some((alert) => alert.decision === null)) return "open";
  if (main.some((alert) => alert.decision?.action === "cancel")) return "cancelled";
  return "accepted";
}

export function counts(prescriptions: PrescriptionOut[]): Record<Column, number> {
  const result: Record<Column, number> = { ok: 0, caution: 0, no: 0, look: 0 };
  for (const prescription of prescriptions) result[columnOf(prescription)] += 1;
  return result;
}

// --- Texts --------------------------------------------------------------------

const DOSE_TEXT: Record<NonNullable<PrescriptionOut["dose_status"]>, string> = {
  within_range: "в норме",
  exceeded: "выше допустимой",
  range_not_available: "диапазон не известен",
};

export function doseLine(prescription: PrescriptionOut): { text: string; tone: "ok" | "bad" | "unknown" } {
  const daily = Math.round(prescription.dose_mg * prescription.times_per_day * 100) / 100;
  const status = prescription.dose_status ?? "range_not_available";
  const tone = status === "within_range" ? "ok" : status === "exceeded" ? "bad" : "unknown";
  return { text: `${daily} мг/сут ${DOSE_TEXT[status]}`, tone };
}

function timesText(n: number): string {
  const last = n % 10;
  const lastTwo = n % 100;
  if (lastTwo >= 11 && lastTwo <= 14) return `${n} раз в день`;
  return `${n} ${last >= 2 && last <= 4 ? "раза" : "раз"} в день`;
}

function daysText(n: number): string {
  const last = n % 10;
  const lastTwo = n % 100;
  if (lastTwo >= 11 && lastTwo <= 14) return `${n} дней`;
  if (last === 1) return `${n} день`;
  if (last >= 2 && last <= 4) return `${n} дня`;
  return `${n} дней`;
}

export function regimenLine(prescription: Pick<PrescriptionOut, "dose_mg" | "times_per_day" | "duration_days" | "intake_condition">): string {
  return [
    `${prescription.dose_mg} мг`,
    timesText(prescription.times_per_day),
    daysText(prescription.duration_days),
    prescription.intake_condition,
  ]
    .filter(Boolean)
    .join(" · ");
}

// A rule text as one sentence: trimmed, with exactly one full stop at the end.
export function sentence(text: string): string {
  const body = text.trim().replace(/[.\s]+$/, "");
  return body ? `${body[0].toUpperCase()}${body.slice(1)}.` : "";
}

// "DailyMed, v2026-03, 01.03.2026"
export function sourceLine(alert: AlertOut): string {
  const [y, m, d] = alert.source.date.split("-");
  return `${alert.source.name}, ${alert.source.version}, ${d}.${m}.${y}`;
}

// Version and date first, so they stay visible when a long source name is cut.
export function sourceShort(alert: AlertOut): string {
  const [y, m, d] = alert.source.date.split("-");
  return `${alert.source.version} · ${d}.${m}.${y} · ${alert.source.name}`;
}

// --- Checks of the input --------------------------------------------------------

export function commentError(comment: string): string | null {
  if (!comment.trim()) return "Напишите, почему вы принимаете риск";
  if (comment.length > 1000) return "Комментарий длиннее 1000 знаков";
  return null;
}

export type ProposalDraft = { dose: string; times: string; days: string; intake: string };

export function proposalError(draft: ProposalDraft): string | null {
  const dose = Number(draft.dose.replace(",", "."));
  const times = Number(draft.times);
  const days = Number(draft.days);
  if (!(dose > 0) || dose > 100_000) return "Доза — число мг больше нуля";
  if (!Number.isInteger(times) || times < 1 || times > 24) return "Приёмов в день — от 1 до 24";
  if (!Number.isInteger(days) || days < 1 || days > 365) return "Курс — от 1 до 365 дней";
  return null;
}

export function toProposal(drugId: number, draft: ProposalDraft, visitId: number | null): ProposalIn {
  const problem = proposalError(draft);
  if (problem) throw new Error(problem);
  return {
    drug_id: drugId,
    dose_mg: Number(draft.dose.replace(",", ".")),
    times_per_day: Number(draft.times),
    duration_days: Number(draft.days),
    intake_condition: draft.intake.trim() || null,
    visit_id: visitId,
  };
}
