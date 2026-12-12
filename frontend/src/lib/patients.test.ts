import { describe, expect, it } from "vitest";
import { MOCK_PATIENTS } from "./mock";
import { filterPatients, timeOf } from "./patients";

const names = (list: { full_name: string }[]) => list.map((p) => p.full_name);

describe("filterPatients", () => {
  it("lists risk first, then to check, then normal, each by name", () => {
    const statuses = filterPatients(MOCK_PATIENTS, "", "all").map((p) => p.status);
    expect(statuses).toEqual([...statuses].sort((a, b) => ["risk", "to_check", "normal"].indexOf(a) - ["risk", "to_check", "normal"].indexOf(b)));
    expect(names(filterPatients(MOCK_PATIENTS, "", "risk"))).toEqual(["Аружан Тлеубаева", "Ёлдыз Каримова"]);
  });

  it("shows only the chosen status", () => {
    for (const status of ["risk", "to_check", "normal"] as const) {
      const list = filterPatients(MOCK_PATIENTS, "", status);
      expect(list.length).toBeGreaterThan(0);
      expect(list.every((p) => p.status === status)).toBe(true);
    }
  });

  it("searches by name ignoring case", () => {
    expect(names(filterPatients(MOCK_PATIENTS, "АРУЖАН", "all"))).toEqual(["Аружан Тлеубаева"]);
    expect(names(filterPatients(MOCK_PATIENTS, "тлеуб", "all"))).toEqual(["Аружан Тлеубаева"]);
  });

  it("treats ё and е as the same letter", () => {
    expect(names(filterPatients(MOCK_PATIENTS, "елдыз", "all"))).toEqual(["Ёлдыз Каримова"]);
    expect(names(filterPatients(MOCK_PATIENTS, "Евелина", "all"))).toEqual(["Евелина Петрова"]);
  });

  it("needs every word of the query in the name", () => {
    expect(names(filterPatients(MOCK_PATIENTS, "  марат  жумаб ", "all"))).toEqual(["Марат Жумабеков"]);
    expect(filterPatients(MOCK_PATIENTS, "марат петрова", "all")).toEqual([]);
  });

  it("combines search and status", () => {
    expect(filterPatients(MOCK_PATIENTS, "аружан", "normal")).toEqual([]);
    expect(names(filterPatients(MOCK_PATIENTS, "ов", "to_check"))).toEqual(["Данияр Касенов", "Марат Жумабеков", "Тимур Беков"]);
  });

  it("does not change the list it was given", () => {
    const before = names(MOCK_PATIENTS);
    filterPatients(MOCK_PATIENTS, "", "all");
    expect(names(MOCK_PATIENTS)).toEqual(before);
  });
});

describe("timeOf", () => {
  it("shows the time of the next appointment or a dash", () => {
    expect(timeOf("2026-10-21T09:30:00")).toBe("09:30");
    expect(timeOf(null)).toBe("—");
  });
});
