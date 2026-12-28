// The visit record and the doctor's decisions on extracted entities (FR-16, FR-17, FR-18).
// Types follow backend/app/api/visits.py, extraction.py and history.py.

import { normalise } from "./text";
import { labels, tr } from "@/lib/i18n";

export const NOTE_LIMIT = 5000;

// --- API shapes -------------------------------------------------------------

export type ExtractedKind = "condition" | "allergy" | "medication" | "observation";
export type EntryKind = "condition" | "past_illness" | "allergy" | "medication" | "note";

export type Suggestion = {
  id: number;
  kind: ExtractedKind;
  entry_kind: EntryKind;
  text: string;
  dose: string | null;
  frequency: string | null;
  drug_id: number | null;
  code: string | null;
  code_name: string | null;
  mapped: boolean; // false: a medicine or allergy with no active substance (FR-19)
  decision: string;
  created_at: string;
};

export type ExtractionOut = {
  visit_id: number;
  visit_version: number;
  available: boolean;
  error: string | null;
  model: string;
  seconds: number;
  suggestions: Suggestion[];
  negated: string[];
};

export type EntryOut = {
  id: number;
  kind: EntryKind;
  title: string;
  code: string | null;
  drug_id: number | null;
  details: string | null;
  source: string;
  recorded_at: string;
  mapped: boolean;
};

export type VisitOut = {
  id: number;
  patient_id: number;
  doctor_id: number;
  appointment_id: number | null;
  note: string;
  version: number;
  created_at: string;
  entries: EntryOut[];
  questionnaire: EntryOut[];
};

export type EntityIn = {
  verdict: "confirm" | "edit" | "reject";
  kind: EntryKind;
  title: string;
  code: string | null;
  drug_id: number | null;
  details: string | null;
  suggestion_id: number | null;
};

export type EntitiesOut = { saved: EntryOut[]; already_in_history: EntryOut[]; rejected: number };

export type { HistoryItem } from "./patients";

// --- Labels -----------------------------------------------------------------

export const KIND_LABEL: Record<ExtractedKind, string> = labels({
  condition: "диагноз",
  medication: "препарат",
  allergy: "аллергия",
  observation: "осмотр",
});

export const ENTRY_KIND_OPTIONS: { value: EntryKind; label: string }[] = labels([
  { value: "condition", label: "Диагноз" },
  { value: "medication", label: "Препарат" },
  { value: "allergy", label: "Аллергия" },
  { value: "note", label: "Осмотр" },
]);

const ENTRY_TO_EXTRACTED: Record<EntryKind, ExtractedKind> = {
  condition: "condition",
  past_illness: "condition",
  medication: "medication",
  allergy: "allergy",
  note: "observation",
};

export function extractedKindOf(kind: EntryKind): ExtractedKind {
  return ENTRY_TO_EXTRACTED[kind];
}

// --- The note ---------------------------------------------------------------

export type RecordFields = {
  complaints: string;
  temperature: string;
  pressure: string;
  pulse: string;
  saturation: string;
  exam: string;
  diagnosis: string;
};

export const EMPTY_RECORD: RecordFields = {
  complaints: "",
  temperature: "",
  pressure: "",
  pulse: "",
  saturation: "",
  exam: "",
  diagnosis: "",
};

// The backend keeps one free-text note (FR-16); the form fields become its sections.
export function composeNote(fields: RecordFields): string {
  const vitals = [
    fields.temperature.trim() && `температура ${fields.temperature.trim()} °C`,
    fields.pressure.trim() && `давление ${fields.pressure.trim()}`,
    fields.pulse.trim() && `пульс ${fields.pulse.trim()}`,
    fields.saturation.trim() && `сатурация ${fields.saturation.trim()} %`,
  ].filter(Boolean);
  const exam = [vitals.join(", "), fields.exam.trim()].filter(Boolean).join(". ");
  return [
    fields.complaints.trim() && `Жалобы: ${fields.complaints.trim()}`,
    exam && `Осмотр: ${exam}`,
    fields.diagnosis.trim() && `Диагноз: ${fields.diagnosis.trim()}`,
  ]
    .filter(Boolean)
    .join("\n");
}

// Adds a chip's word to a comma-separated text, once.
export function appendWord(text: string, word: string): string {
  const parts = text
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
  if (parts.some((part) => normalise(part) === normalise(word))) return text;
  const lead = parts.length === 0 ? word : word.toLocaleLowerCase("ru");
  return text.trim() ? `${text.trim().replace(/[,.]$/, "")}, ${lead}` : lead;
}

// --- Highlighting the found entities in the note ----------------------------

export type Segment = { text: string; kind: ExtractedKind | null };

// Splits the note into plain text and the first occurrence of each entity
// (case and ё/е ignored). Overlapping matches keep the earlier, longer one.
export function highlight(note: string, items: { text: string; kind: ExtractedKind }[]): Segment[] {
  const plain = normalise(note);
  const spans: { start: number; end: number; kind: ExtractedKind }[] = [];
  const byLength = [...items].sort((a, b) => b.text.length - a.text.length);
  for (const item of byLength) {
    const needle = normalise(item.text.trim());
    if (!needle) continue;
    let from = 0;
    while (from <= plain.length) {
      const start = plain.indexOf(needle, from);
      if (start < 0) break;
      const end = start + needle.length;
      if (!spans.some((span) => start < span.end && end > span.start)) {
        spans.push({ start, end, kind: item.kind });
        break;
      }
      from = start + 1;
    }
  }
  spans.sort((a, b) => a.start - b.start);
  const segments: Segment[] = [];
  let at = 0;
  for (const span of spans) {
    if (span.start > at) segments.push({ text: note.slice(at, span.start), kind: null });
    segments.push({ text: note.slice(span.start, span.end), kind: span.kind });
    at = span.end;
  }
  if (at < note.length) segments.push({ text: note.slice(at), kind: null });
  return segments;
}

// --- Decisions --------------------------------------------------------------

export type Draft = { kind: EntryKind; title: string; details: string; code: string };

export type Decision =
  | { state: "pending" }
  | { state: "confirm" }
  | { state: "reject" }
  | { state: "edit"; draft: Draft };

export function detailsOf(suggestion: Pick<Suggestion, "dose" | "frequency">): string {
  return [suggestion.dose, suggestion.frequency].filter(Boolean).join(", ");
}

export function draftOf(suggestion: Suggestion): Draft {
  return {
    kind: suggestion.entry_kind,
    title: suggestion.text,
    details: detailsOf(suggestion),
    code: suggestion.code ?? "",
  };
}

const isCondition = (kind: EntryKind) => kind === "condition" || kind === "past_illness";

// A field of the edit form changed. Renaming a diagnosis clears the ICD-10 code that
// belonged to the old name, unless the doctor has already typed a code of their own.
export function withField(draft: Draft, initial: Draft, key: keyof Draft, value: string): Draft {
  const next = { ...draft, [key]: value } as Draft;
  if (key === "title" && isCondition(next.kind) && draft.code === initial.code && normalise(value.trim()) !== normalise(initial.title.trim())) {
    next.code = "";
  }
  if (key === "title" && normalise(value.trim()) === normalise(initial.title.trim()) && draft.code === "" && isCondition(next.kind)) {
    next.code = initial.code;
  }
  return next;
}

export const ICD_CODE = /^[A-Z][0-9]{2}(\.[0-9]{1,2})?$/;

export function draftError(draft: Draft): string | null {
  if (!draft.title.trim()) return tr("Введите название");
  if (draft.title.trim().length > 300) return tr("Название длиннее 300 знаков");
  if (draft.details.length > 2000) return tr("Подробности длиннее 2000 знаков");
  const code = draft.code.trim().toUpperCase();
  if (code && !ICD_CODE.test(code)) return tr("Код МКБ-10 в виде J03.9");
  return null;
}

export function allDecided(decisions: Decision[]): boolean {
  return decisions.every((decision) => decision.state !== "pending");
}

// What goes to POST /visits/{id}/entities. Refuses to build anything while a
// suggestion is still undecided: nothing unconfirmed may reach the check (FR-18).
export function toEntities(
  suggestions: Suggestion[],
  decisions: Decision[],
  manual: Draft[] = [],
): EntityIn[] {
  if (suggestions.length !== decisions.length) throw new Error("Every suggestion needs a decision");
  if (!allDecided(decisions)) throw new Error("Some suggestions are not decided yet");

  const entities = suggestions.map((suggestion, index): EntityIn => {
    const decision = decisions[index];
    const base = {
      kind: suggestion.entry_kind,
      title: suggestion.text,
      code: suggestion.code,
      drug_id: suggestion.drug_id,
      details: detailsOf(suggestion) || null,
      suggestion_id: suggestion.id,
    };
    if (decision.state === "edit") {
      const draft = decision.draft;
      const sameName = normalise(draft.title.trim()) === normalise(suggestion.text);
      const sameSubstance = draft.kind === suggestion.entry_kind && sameName;
      const code = draft.code.trim().toUpperCase();
      // The suggested code describes the suggested name: a renamed diagnosis keeps it only
      // if the doctor typed it in again.
      const keptOldCode = !sameName && suggestion.code !== null && code === suggestion.code;
      return {
        ...base,
        verdict: "edit",
        kind: draft.kind,
        title: draft.title.trim(),
        details: draft.details.trim() || null,
        code: keptOldCode ? null : code || null,
        // A renamed medicine is no longer the substance the system matched.
        drug_id: sameSubstance ? suggestion.drug_id : null,
      };
    }
    return { ...base, verdict: decision.state === "confirm" ? "confirm" : "reject" };
  });

  const added = manual.map(
    (draft): EntityIn => ({
      verdict: "confirm",
      kind: draft.kind,
      title: draft.title.trim(),
      code: draft.code.trim().toUpperCase() || null,
      drug_id: null,
      details: draft.details.trim() || null,
      suggestion_id: null,
    }),
  );
  return [...entities, ...added];
}
