import { describe, expect, it } from "vitest";
import {
  allDecided,
  appendWord,
  composeNote,
  draftError,
  draftOf,
  EMPTY_RECORD,
  highlight,
  toEntities,
  type Decision,
  type Suggestion,
  withField,
} from "./visits";

function suggestion(over: Partial<Suggestion>): Suggestion {
  return {
    id: 1,
    kind: "medication",
    entry_kind: "medication",
    text: "ибупрофен",
    dose: "400 мг",
    frequency: "2 раза в день",
    drug_id: 7,
    code: null,
    code_name: null,
    mapped: true,
    decision: "pending",
    created_at: "2026-10-21T09:30:00",
    ...over,
  };
}

const ibuprofen = suggestion({ id: 1 });
const tonsillitis = suggestion({ id: 2, kind: "condition", entry_kind: "condition", text: "острый тонзиллит", dose: null, frequency: null, drug_id: null, code: "J03.9" });
const penicillin = suggestion({ id: 3, kind: "allergy", entry_kind: "allergy", text: "пенициллин", dose: null, frequency: null, drug_id: 11 });

describe("toEntities", () => {
  it("refuses while any suggestion is undecided (FR-18)", () => {
    const decisions: Decision[] = [{ state: "confirm" }, { state: "pending" }];
    expect(allDecided(decisions)).toBe(false);
    expect(() => toEntities([ibuprofen, tonsillitis], decisions)).toThrow();
  });

  it("refuses when a suggestion has no decision at all", () => {
    expect(() => toEntities([ibuprofen, tonsillitis], [{ state: "confirm" }])).toThrow();
  });

  it("sends confirmations as they were suggested, with the suggestion id", () => {
    const [entity] = toEntities([ibuprofen], [{ state: "confirm" }]);
    expect(entity).toEqual({
      verdict: "confirm",
      kind: "medication",
      title: "ибупрофен",
      code: null,
      drug_id: 7,
      details: "400 мг, 2 раза в день",
      suggestion_id: 1,
    });
  });

  it("sends rejections too, so the suggestion is recorded as rejected", () => {
    const [entity] = toEntities([penicillin], [{ state: "reject" }]);
    expect(entity.verdict).toBe("reject");
    expect(entity.suggestion_id).toBe(3);
  });

  it("keeps the matched substance when only the dose changes", () => {
    const draft = { ...draftOf(ibuprofen), details: "200 мг по требованию" };
    const [entity] = toEntities([ibuprofen], [{ state: "edit", draft }]);
    expect(entity).toMatchObject({ verdict: "edit", drug_id: 7, details: "200 мг по требованию" });
  });

  it("drops the matched substance when the medicine is renamed", () => {
    const draft = { ...draftOf(ibuprofen), title: "парацетамол" };
    const [entity] = toEntities([ibuprofen], [{ state: "edit", draft }]);
    expect(entity).toMatchObject({ verdict: "edit", title: "парацетамол", drug_id: null });
  });

  it("upper-cases the ICD-10 code and turns empty fields into null", () => {
    const draft = { ...draftOf(tonsillitis), code: " j02.9 ", details: "  " };
    const [entity] = toEntities([tonsillitis], [{ state: "edit", draft }]);
    expect(entity).toMatchObject({ code: "J02.9", details: null });
  });

  it("adds entities typed by hand as confirmations without a suggestion", () => {
    const entities = toEntities([], [], [{ kind: "allergy", title: " аспирин ", details: "", code: "" }]);
    expect(entities).toEqual([
      { verdict: "confirm", kind: "allergy", title: "аспирин", code: null, drug_id: null, details: null, suggestion_id: null },
    ]);
  });
});

describe("renaming a diagnosis", () => {
  it("clears the old ICD-10 code in the form when the name changes", () => {
    const initial = draftOf(tonsillitis);
    const renamed = withField(initial, initial, "title", "острый фарингит");
    expect(renamed.code).toBe("");
    expect(withField(renamed, initial, "title", "острый тонзиллит").code).toBe("J03.9");
  });

  it("keeps a code the doctor typed for the new name", () => {
    const initial = draftOf(tonsillitis);
    let draft = withField(initial, initial, "title", "острый фарингит");
    draft = withField(draft, initial, "code", "J02.9");
    draft = withField(draft, initial, "title", "острый фарингит, стрептококковый");
    expect(draft.code).toBe("J02.9");
  });

  it("does not send the old code for a renamed diagnosis", () => {
    const draft = { ...draftOf(tonsillitis), title: "острый фарингит" };
    const [entity] = toEntities([tonsillitis], [{ state: "edit", draft }]);
    expect(entity).toMatchObject({ title: "острый фарингит", code: null });
  });

  it("keeps the code when only the details change", () => {
    const draft = { ...draftOf(tonsillitis), details: "предварительный" };
    const [entity] = toEntities([tonsillitis], [{ state: "edit", draft }]);
    expect(entity.code).toBe("J03.9");
  });
});

describe("draftError", () => {
  it("checks the title and the ICD-10 code", () => {
    expect(draftError({ kind: "condition", title: " ", details: "", code: "" })).toBe("Введите название");
    expect(draftError({ kind: "condition", title: "тонзиллит", details: "", code: "J3" })).toMatch("МКБ-10");
    expect(draftError({ kind: "condition", title: "тонзиллит", details: "", code: "j03.9" })).toBeNull();
  });
});

describe("composeNote", () => {
  it("joins the filled fields into labelled sections", () => {
    const note = composeNote({
      ...EMPTY_RECORD,
      complaints: "боль в горле, температура третий день",
      temperature: "38,2",
      pulse: "88",
      exam: "зев гиперемирован",
      diagnosis: "острый тонзиллит",
    });
    expect(note).toBe(
      "Жалобы: боль в горле, температура третий день\n" +
        "Осмотр: температура 38,2 °C, пульс 88. зев гиперемирован\n" +
        "Диагноз: острый тонзиллит",
    );
  });

  it("is empty when nothing is filled", () => {
    expect(composeNote(EMPTY_RECORD)).toBe("");
  });
});

describe("appendWord", () => {
  it("adds a chip once, in lower case after the first", () => {
    let text = appendWord("", "Кашель");
    text = appendWord(text, "Температура");
    text = appendWord(text, "кашель");
    expect(text).toBe("Кашель, температура");
  });
});

describe("highlight", () => {
  it("marks each entity once, ignoring case and ё", () => {
    const segments = highlight("Принимала Ибупрофен. Аллергия на пенициллин, налёты на миндалинах.", [
      { text: "ибупрофен", kind: "medication" },
      { text: "пенициллин", kind: "allergy" },
      { text: "налеты на миндалинах", kind: "observation" },
    ]);
    expect(segments.filter((s) => s.kind).map((s) => [s.text, s.kind])).toEqual([
      ["Ибупрофен", "medication"],
      ["пенициллин", "allergy"],
      ["налёты на миндалинах", "observation"],
    ]);
    expect(segments.map((s) => s.text).join("")).toBe("Принимала Ибупрофен. Аллергия на пенициллин, налёты на миндалинах.");
  });

  it("does not overlap: the longer entity wins", () => {
    const segments = highlight("острый тонзиллит", [
      { text: "тонзиллит", kind: "condition" },
      { text: "острый тонзиллит", kind: "condition" },
    ]);
    expect(segments).toEqual([{ text: "острый тонзиллит", kind: "condition" }]);
  });

  it("leaves text without matches as it is", () => {
    expect(highlight("жалоб нет", [{ text: "кашель", kind: "observation" }])).toEqual([{ text: "жалоб нет", kind: null }]);
  });
});
