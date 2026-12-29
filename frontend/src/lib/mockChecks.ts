// Demo-mode stand-ins for the medicine search and the safety check. The rules here
// are a handful of examples for trying the screen; the real ones are the Drug Safety
// Engine of the backend.

import { MOCK_PATIENTS } from "./mock";
import type { AlertOut, DecisionAction, DecisionOut, DrugOut, ExplanationOut, Level, PrescriptionOut, ProposalIn, RuleKind } from "./prescriptions";
import { normalise } from "./text";

const DRUGS: (DrugOut & { maxDaily?: number })[] = [
  { id: 1, ingredient: "ibuprofen", name: "ибупрофен", drug_class: "nsaid", matched: "", brands: ["Нурофен", "Ибуфен", "Адвил"], maxDaily: 1200 },
  { id: 2, ingredient: "paracetamol", name: "парацетамол", drug_class: "analgesic", matched: "", brands: ["Панадол", "Эффералган"], maxDaily: 4000 },
  { id: 3, ingredient: "amoxicillin", name: "амоксициллин", drug_class: "penicillin", matched: "", brands: ["Флемоксин", "Амосин"], maxDaily: 3000 },
  { id: 4, ingredient: "azithromycin", name: "азитромицин", drug_class: "macrolide", matched: "", brands: ["Сумамед", "Азитрал"], maxDaily: 500 },
  { id: 5, ingredient: "omeprazole", name: "омепразол", drug_class: "ppi", matched: "", brands: ["Омез", "Ультоп"], maxDaily: 40 },
  { id: 6, ingredient: "cetirizine", name: "цетиризин", drug_class: "antihistamine", matched: "", brands: ["Зиртек", "Зодак"], maxDaily: 10 },
  { id: 7, ingredient: "diclofenac", name: "диклофенак", drug_class: "nsaid", matched: "", brands: ["Вольтарен", "Ортофен"], maxDaily: 150 },
  { id: 8, ingredient: "warfarin", name: "варфарин", drug_class: "anticoagulant", matched: "", brands: ["Варфарекс"] },
  { id: 9, ingredient: "metformin", name: "метформин", drug_class: "biguanide", matched: "", brands: ["Глюкофаж", "Сиофор"], maxDaily: 3000 },
  { id: 10, ingredient: "clarithromycin", name: "кларитромицин", drug_class: "macrolide", matched: "", brands: ["Клацид"], maxDaily: 1000 },
];

const SOURCE = { name: "MedGuard curated rules (demo)", version: "2026.1", date: "2026-09-01" };
let nextId = 5000;
const prescriptions = new Map<number, PrescriptionOut>();

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function mockSearchDrugs(q: string): Promise<DrugOut[]> {
  await wait(120);
  const words = normalise(q).split(/[^0-9a-zа-я]+/).filter(Boolean);
  return DRUGS.flatMap(({ maxDaily: _unused, ...drug }) => {
    void _unused;
    const names = [drug.name, drug.ingredient, ...drug.brands];
    const matched = words.length === 0 ? drug.name : names.find((n) => words.every((w) => normalise(n).split(/\s+/).some((part) => part.startsWith(w))));
    return matched ? [{ ...drug, matched }] : [];
  }).slice(0, 10);
}

function alert(level: Level, kind: RuleKind, proposed: string, conflicting: string, mechanism: string, factor: string, recommendation: string): AlertOut {
  return {
    id: nextId++,
    level,
    kind,
    proposed,
    conflicting,
    mechanism,
    patient_factor: factor,
    recommendation,
    source: SOURCE,
    rule_code: `DEMO-${kind}`,
    collapsed_by_default: level === "informational",
    decision: null,
    explanation: null,
    explanation_mode: null,
  };
}

export async function mockPropose(patientId: number, body: ProposalIn): Promise<PrescriptionOut> {
  await wait(700);
  const drug = DRUGS.find((d) => d.id === body.drug_id);
  if (!drug) throw new Error("Unknown medicine");
  const patient = MOCK_PATIENTS.find((p) => p.id === patientId);
  const allergies = normalise((patient?.allergies ?? []).join(" "));
  const chronic = normalise((patient?.chronic ?? []).join(" "));
  const medicines = normalise((patient?.medicines ?? []).join(" "));
  const alerts: AlertOut[] = [];

  if (drug.drug_class === "penicillin" && allergies.includes("пеницилл")) {
    alerts.push(alert("critical", "allergy", drug.ingredient, "аллергия на пенициллины", "перекрёстная аллергия внутри класса пенициллинов", patient!.allergies[0], "не назначать, заменить макролидом"));
  }
  if (drug.drug_class === "nsaid" && chronic.includes("гастрит")) {
    alerts.push(alert("review", "contraindication", drug.ingredient, "гастрит", "НПВС повышают риск язвы и кровотечения", "хронический гастрит в истории", "назначить с ИПП или заменить парацетамолом"));
  }
  if (drug.drug_class === "nsaid" && ["ибупрофен", "диклофенак", "напроксен"].some((n) => medicines.includes(n) && n !== drug.name)) {
    alerts.push(alert("review", "duplication", drug.ingredient, "другой НПВС в приёме", "два препарата одного класса", "уже принимает НПВС", "оставить один НПВС"));
  }
  if (drug.drug_class === "nsaid" && medicines.includes(drug.name)) {
    alerts.push(alert("review", "duplication", drug.ingredient, `${drug.name} в текущем приёме`, "тот же препарат уже назначен", `принимает ${drug.name}`, "не дублировать, скорректировать дозу"));
  }
  if (drug.drug_class === "macrolide" && medicines.includes("варфарин")) {
    alerts.push(alert("critical", "interaction", drug.ingredient, "варфарин", "усиливает действие варфарина, риск кровотечения", "принимает варфарин", "заменить, контроль МНО"));
  }
  if (drug.drug_class === "antihistamine") {
    alerts.push(alert("informational", "interaction", drug.ingredient, "алкоголь", "усиливает сонливость", "общее предупреждение", "предупредить пациента"));
  }
  const daily = body.dose_mg * body.times_per_day;
  let doseStatus: PrescriptionOut["dose_status"] = "range_not_available";
  if (drug.maxDaily) {
    doseStatus = daily > drug.maxDaily ? "exceeded" : "within_range";
    if (doseStatus === "exceeded") {
      alerts.push(alert("critical", "dose", drug.ingredient, `${daily} мг в сутки`, `выше максимума ${drug.maxDaily} мг в сутки`, "доза для взрослого", "уменьшить дозу"));
    }
  }
  const order: Record<Level, number> = { critical: 0, review: 1, informational: 2 };
  alerts.sort((a, b) => order[a.level] - order[b.level]);
  const gaps = drug.maxDaily ? [] : ["нет диапазона дозы для этого препарата"];
  const result: PrescriptionOut = {
    id: nextId++,
    patient_id: patientId,
    drug_id: drug.id,
    drug: drug.ingredient,
    dose_mg: body.dose_mg,
    times_per_day: body.times_per_day,
    duration_days: body.duration_days,
    intake_condition: body.intake_condition,
    summary: alerts.length ? "alerts" : gaps.length ? "insufficient_data" : "no_findings",
    dose_status: doseStatus,
    gaps,
    open_critical: alerts.filter((a) => a.level === "critical").length,
    alerts,
    created_at: new Date().toISOString(),
  };
  prescriptions.set(result.id, result);
  return result;
}

export async function mockDecideAlert(alertId: number, action: DecisionAction, comment: string | null): Promise<DecisionOut> {
  await wait(250);
  if (action === "accept_risk" && !comment?.trim()) throw Object.assign(new Error("A comment is required to accept a risk"), { status: 422 });
  for (const prescription of prescriptions.values()) {
    const found = prescription.alerts.find((a) => a.id === alertId);
    if (!found) continue;
    if (found.decision) throw Object.assign(new Error("This alert already has a decision"), { status: 409 });
    found.decision = { id: nextId++, alert_id: alertId, doctor_id: 1, action, comment: comment?.trim() || null, created_at: new Date().toISOString() };
    return found.decision;
  }
  throw Object.assign(new Error("No access to this alert"), { status: 403 });
}

export async function mockGetPrescription(id: number): Promise<PrescriptionOut> {
  await wait(80);
  const found = prescriptions.get(id);
  if (!found) throw Object.assign(new Error("No access to this prescription"), { status: 403 });
  return structuredClone(found);
}

export async function mockExplain(alertId: number): Promise<ExplanationOut> {
  await wait(600);
  return {
    alert_id: alertId,
    mode: "fallback",
    text: "Демо-режим: здесь будет объяснение модели со ссылкой на раздел инструкции.",
    reason: null,
    model: "demo",
    passages: [],
    stored: false,
    created_at: null,
  };
}
