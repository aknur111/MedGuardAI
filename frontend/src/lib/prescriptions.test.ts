import { describe, expect, it } from "vitest";
import {
  columnOf,
  commentError,
  counts,
  doseLine,
  explanationModeText,
  infoAlerts,
  openAlerts,
  outcomeOf,
  proposalError,
  regimenLine,
  sentence,
  sourceLine,
  toProposal,
  type AlertOut,
  type PrescriptionOut,
} from "./prescriptions";

function alert(over: Partial<AlertOut>): AlertOut {
  return {
    id: 1,
    level: "critical",
    kind: "allergy",
    proposed: "amoxicillin",
    conflicting: "пенициллины",
    mechanism: "перекрёстная аллергия",
    patient_factor: "аллергия на пенициллин",
    recommendation: "заменить",
    source: { name: "DailyMed", version: "2026-03", date: "2026-03-01" },
    rule_code: "A-1",
    collapsed_by_default: false,
    decision: null,
    explanation: null,
    explanation_mode: null,
    ...over,
  };
}

function prescription(over: Partial<PrescriptionOut>): PrescriptionOut {
  return {
    id: 1,
    patient_id: 1,
    drug_id: 1,
    drug: "amoxicillin",
    dose_mg: 500,
    times_per_day: 3,
    duration_days: 7,
    intake_condition: null,
    summary: "no_findings",
    dose_status: "within_range",
    gaps: [],
    open_critical: 0,
    alerts: [],
    created_at: "2026-10-21T10:00:00",
    ...over,
  };
}

const decision = (action: "accept_risk" | "cancel") => ({ id: 9, alert_id: 1, doctor_id: 1, action, comment: "x", created_at: "" });

describe("columnOf", () => {
  it("puts a medicine by its worst alert", () => {
    expect(columnOf(prescription({ summary: "alerts", alerts: [alert({ level: "review" }), alert({ level: "critical" })] }))).toBe("no");
    expect(columnOf(prescription({ summary: "alerts", alerts: [alert({ level: "review" }), alert({ level: "informational" })] }))).toBe("caution");
  });

  it("shows no findings and informational-only as can be prescribed", () => {
    expect(columnOf(prescription({}))).toBe("ok");
    expect(columnOf(prescription({ summary: "alerts", alerts: [alert({ level: "informational" })] }))).toBe("ok");
  });

  it("never shows missing data as safe", () => {
    expect(columnOf(prescription({ summary: "insufficient_data", gaps: ["нет диапазона"] }))).toBe("look");
  });

  it("looks at the gaps themselves, not only at the summary", () => {
    expect(columnOf(prescription({ summary: "no_findings", gaps: ["нет кода МКБ-10"] }))).toBe("look");
    expect(columnOf(prescription({ summary: "alerts", gaps: ["нет диапазона"], alerts: [alert({ level: "informational" })] }))).toBe("look");
    // A real alert still decides the column; the gap is shown on the card.
    expect(columnOf(prescription({ summary: "alerts", gaps: ["нет диапазона"], alerts: [alert({ level: "review" })] }))).toBe("caution");
  });

  it("keeps a medicine in its column after the risk is accepted (critical cannot be hidden)", () => {
    const p = prescription({ summary: "alerts", alerts: [alert({ decision: decision("accept_risk") })] });
    expect(columnOf(p)).toBe("no");
    expect(outcomeOf(p)).toBe("accepted");
  });
});

describe("decisions", () => {
  it("lists only critical and review alerts without a decision as open", () => {
    const p = prescription({
      alerts: [alert({ id: 1 }), alert({ id: 2, level: "review", decision: decision("accept_risk") }), alert({ id: 3, level: "informational" })],
    });
    expect(openAlerts(p).map((a) => a.id)).toEqual([1]);
    expect(outcomeOf(p)).toBe("open");
  });

  it("knows a cancelled and a clear medicine", () => {
    expect(outcomeOf(prescription({ alerts: [alert({ decision: decision("cancel") })] }))).toBe("cancelled");
    expect(outcomeOf(prescription({ alerts: [alert({ level: "informational" })] }))).toBe("clear");
  });

  it("requires a comment to accept a risk (FR-29)", () => {
    expect(commentError("")).not.toBeNull();
    expect(commentError("   ")).not.toBeNull();
    expect(commentError("x".repeat(1001))).not.toBeNull();
    expect(commentError("Аллергия была в детстве, тест отрицательный")).toBeNull();
  });
});

describe("counts and lists", () => {
  it("counts medicines by column and collects informational alerts", () => {
    const list = [
      prescription({ id: 1 }),
      prescription({ id: 2, alerts: [alert({ level: "critical" })] }),
      prescription({ id: 3, alerts: [alert({ level: "review" }), alert({ id: 7, level: "informational" })] }),
      prescription({ id: 4, summary: "insufficient_data" }),
    ];
    expect(counts(list)).toEqual({ ok: 1, caution: 1, no: 1, look: 1 });
    expect(infoAlerts(list).map((a) => a.id)).toEqual([7]);
  });
});

describe("explanation mode", () => {
  it("names how the explanation was made", () => {
    expect(explanationModeText("generated")).toContain("модели");
    expect(explanationModeText("fallback")).toContain("текст правила");
    expect(explanationModeText(null)).toBe("Объяснение");
  });
});

describe("texts", () => {
  it("writes the regimen and the daily dose", () => {
    expect(regimenLine(prescription({ intake_condition: "после еды" }))).toBe("500 мг · 3 раза в день · 7 дней · после еды");
    expect(regimenLine(prescription({ times_per_day: 1, duration_days: 21 }))).toBe("500 мг · 1 раз в день · 21 день");
    expect(doseLine(prescription({}))).toEqual({ text: "1500 мг/сут в норме", tone: "ok" });
    expect(doseLine(prescription({ dose_status: "exceeded" })).tone).toBe("bad");
    expect(doseLine(prescription({ dose_status: null })).text).toContain("не известен");
  });

  it("makes one sentence of a rule text", () => {
    expect(sentence("The patient is allergic to this active substance.")).toBe("The patient is allergic to this active substance.");
    expect(sentence("усиливает сонливость ")).toBe("Усиливает сонливость.");
    expect(sentence("")).toBe("");
  });

  it("shows the source with version and date (FR-28)", () => {
    expect(sourceLine(alert({}))).toBe("DailyMed, 2026-03, 01.03.2026");
  });
});

describe("proposal", () => {
  it("checks the numbers like the backend does", () => {
    const ok = { dose: "500", times: "3", days: "7", intake: "" };
    expect(proposalError(ok)).toBeNull();
    expect(proposalError({ ...ok, dose: "0" })).not.toBeNull();
    expect(proposalError({ ...ok, times: "25" })).not.toBeNull();
    expect(proposalError({ ...ok, days: "1.5" })).not.toBeNull();
  });

  it("builds the request with a decimal comma and the visit", () => {
    expect(toProposal(4, { dose: "62,5", times: "2", days: "10", intake: " после еды " }, 12)).toEqual({
      drug_id: 4,
      dose_mg: 62.5,
      times_per_day: 2,
      duration_days: 10,
      intake_condition: "после еды",
      visit_id: 12,
    });
  });
});
