// Demo-mode stand-ins for the visit, extraction and history endpoints. The
// "extraction" only looks for a few known words; the real one is the local model.

import { MOCK_PATIENTS } from "./mock";
import type { PatientListItem } from "./patients";
import { normalise } from "./text";
import type { EntitiesOut, EntityIn, ExtractionOut, HistoryItem, Suggestion, VisitOut } from "./visits";

const MEDICINES: Record<string, number> = {
  ибупрофен: 1,
  парацетамол: 2,
  амоксициллин: 3,
  азитромицин: 4,
  омепразол: 5,
  цетиризин: 6,
  метформин: 7,
  лизиноприл: 8,
};
const CONDITIONS: Record<string, string> = {
  "острый тонзиллит": "J03.9",
  "острый бронхит": "J20.9",
  орви: "J06.9",
  пневмония: "J18.9",
  грипп: "J11.1",
  гастрит: "K29.7",
  гипертония: "I10",
  цистит: "N30.9",
  "аллергический ринит": "J30.4",
};
const OBSERVATIONS = ["зев гиперемирован", "налёты на миндалинах", "хрипы", "лимфоузлы увеличены"];

type Store = { visits: Map<number, VisitOut & { versions: string[] }>; suggestions: Map<number, Suggestion & { visit_id: number; version: number }> };
const store: Store = { visits: new Map(), suggestions: new Map() };
let nextId = 100;

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function now() {
  return new Date().toISOString();
}

export async function mockListPatients(query: string): Promise<{ total: number; items: PatientListItem[] }> {
  await wait(150);
  const words = normalise(query).split(/\s+/).filter(Boolean);
  const items = MOCK_PATIENTS.filter((p) => words.every((w) => normalise(p.full_name).includes(w))).map(
    ({ id, full_name, birth_date, sex, status, next_appointment }) => ({ id, full_name, birth_date, sex, status, next_appointment }),
  );
  return { total: items.length, items };
}

export async function mockHistory(patientId: number): Promise<HistoryItem[]> {
  await wait(200);
  const patient = MOCK_PATIENTS.find((p) => p.id === patientId);
  if (!patient) return [];
  let id = patientId * 100;
  const item = (kind: HistoryItem["kind"], title: string, source: HistoryItem["source"] = "doctor_confirmed"): HistoryItem => ({
    id: id++,
    kind,
    title,
    code: null,
    code_name: null,
    drug_id: null,
    details: null,
    source,
    status: "active",
    mapped: true,
    recorded_at: "2026-04-05T10:00:00",
    replaces_id: null,
  });
  return [
    ...patient.allergies.map((t) => item("allergy", t)),
    ...patient.chronic.map((t) => item("condition", t)),
    ...patient.medicines.map((t) => item("medication", t, "patient_reported")),
  ];
}

export async function mockCreateVisit(patientId: number, note: string): Promise<VisitOut> {
  await wait(250);
  const visit = {
    id: nextId++,
    patient_id: patientId,
    doctor_id: 1,
    appointment_id: null,
    note,
    version: 1,
    created_at: now(),
    entries: [],
    questionnaire: [],
    versions: [note],
  };
  store.visits.set(visit.id, visit);
  return visit;
}

export async function mockAddVersion(visitId: number, note: string): Promise<VisitOut> {
  await wait(200);
  const visit = store.visits.get(visitId);
  if (!visit) throw new Error("Unknown visit");
  visit.versions.push(note);
  visit.note = note;
  visit.version = visit.versions.length;
  return visit;
}

function suggestionOf(visitId: number, version: number, over: Partial<Suggestion> & Pick<Suggestion, "kind" | "text">): Suggestion {
  const entryKind = over.kind === "observation" ? "note" : over.kind;
  const row = {
    id: nextId++,
    entry_kind: entryKind,
    dose: null,
    frequency: null,
    drug_id: null,
    code: null,
    code_name: null,
    mapped: true,
    decision: "pending",
    created_at: now(),
    ...over,
  } as Suggestion;
  store.suggestions.set(row.id, { ...row, visit_id: visitId, version });
  return row;
}

export async function mockExtract(visitId: number): Promise<ExtractionOut> {
  await wait(1800);
  const visit = store.visits.get(visitId);
  if (!visit) throw new Error("Unknown visit");
  const note = visit.note;
  const plain = normalise(note);
  const found: Suggestion[] = [];
  const negated: string[] = [];

  if (/аллерги[ия]\s+отрица/.test(plain)) negated.push("аллергии отрицает");
  for (const [name, drugId] of Object.entries(MEDICINES)) {
    const at = plain.indexOf(name);
    if (at < 0) continue;
    const before = plain.slice(Math.max(0, at - 16), at);
    const text = note.slice(at, at + name.length);
    if (/аллерги[яи] на\s*$|на\s*$/.test(before) && /аллерги/.test(plain.slice(Math.max(0, at - 30), at))) {
      found.push(suggestionOf(visitId, visit.version, { kind: "allergy", text, drug_id: drugId }));
      continue;
    }
    const dose = plain.slice(at + name.length).match(/^\s*(\d+\s*мг)/)?.[1] ?? null;
    found.push(suggestionOf(visitId, visit.version, { kind: "medication", text, dose, drug_id: drugId }));
  }
  const allergy = plain.match(/аллерги[яи] на ([а-я]+)/);
  if (allergy && !MEDICINES[allergy[1]]) {
    const start = plain.indexOf(allergy[1]);
    found.push(
      suggestionOf(visitId, visit.version, {
        kind: "allergy",
        text: note.slice(start, start + allergy[1].length),
        mapped: allergy[1].startsWith("пеницилл"),
        drug_id: allergy[1].startsWith("пеницилл") ? 3 : null,
      }),
    );
  }
  for (const [name, code] of Object.entries(CONDITIONS)) {
    const at = plain.indexOf(name);
    if (at >= 0) found.push(suggestionOf(visitId, visit.version, { kind: "condition", text: note.slice(at, at + name.length), code, code_name: name }));
  }
  for (const phrase of OBSERVATIONS) {
    const at = plain.indexOf(normalise(phrase));
    if (at >= 0) found.push(suggestionOf(visitId, visit.version, { kind: "observation", text: note.slice(at, at + phrase.length) }));
  }
  const temp = note.match(/температура\s+\d{2}[.,]\d/i);
  if (temp) found.push(suggestionOf(visitId, visit.version, { kind: "observation", text: temp[0] }));

  return { visit_id: visitId, visit_version: visit.version, available: true, error: null, model: "demo", seconds: 1.8, suggestions: found, negated };
}

export async function mockDecide(visitId: number, entities: EntityIn[]): Promise<EntitiesOut> {
  await wait(400);
  const visit = store.visits.get(visitId);
  if (!visit) throw new Error("Unknown visit");
  for (const entity of entities) {
    if (entity.suggestion_id === null) continue;
    const row = store.suggestions.get(entity.suggestion_id);
    if (!row || row.decision !== "pending") throw new Error("A suggestion is unknown or already answered");
    if (row.version !== visit.version) throw Object.assign(new Error("stale"), { status: 409 });
    row.decision = entity.verdict;
  }
  const saved = entities
    .filter((e) => e.verdict !== "reject")
    .map((e) => ({
      id: nextId++,
      kind: e.kind,
      title: e.title,
      code: e.code,
      drug_id: e.drug_id,
      details: e.details,
      source: "visit_record",
      recorded_at: now(),
      mapped: e.drug_id !== null || (e.kind !== "medication" && e.kind !== "allergy"),
    }));
  return { saved, already_in_history: [], rejected: entities.filter((e) => e.verdict === "reject").length };
}
