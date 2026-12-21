import { describe, expect, it } from "vitest";
import {
  ACTION_TEXT,
  actionText,
  EVENT_COLUMNS,
  filterError,
  journal,
  journalQuery,
  journalTime,
  LOGIN_COLUMNS,
  mockFilter,
  NO_FILTERS,
  objectText,
  OBJECT_TEXT,
  toCsv,
  type EventRow,
} from "./adminData";

const row = (over: Partial<EventRow & { clinic_id: number | null }>) => ({
  time: "2026-10-21T14:40:00+05:00",
  user: "u-1",
  role: "doctor" as const,
  action: "sign_in",
  object_type: null,
  result: "success" as const,
  clinic_id: 1,
  ...over,
});

describe("journalTime", () => {
  it("reads the clinic's local time as sent, whatever the browser's time zone", () => {
    expect(journalTime("2026-10-21T14:40:05.123456+05:00")).toBe("21.10.2026 14:40");
    expect(journalTime("2026-01-02T00:05:00+05:00")).toBe("02.01.2026 00:05");
  });
});

describe("journalQuery", () => {
  it("leaves out empty filters", () => {
    expect(journalQuery(NO_FILTERS)).toBe("");
  });

  it("sends the filters with the names of backend/app/api/journals.py", () => {
    const query = journalQuery(
      { clinic_id: 2, role: "patient", date_from: "2026-10-01", date_to: "2026-10-21", result: "failure" },
      { limit: 50, offset: 100 },
    );
    expect(query).toBe(
      "?clinic_id=2&role=patient&date_from=2026-10-01&date_to=2026-10-21&result=failure&limit=50&offset=100",
    );
  });
});

describe("filterError", () => {
  it("refuses a start date after the end date", () => {
    expect(filterError({ ...NO_FILTERS, date_from: "2026-10-22", date_to: "2026-10-21" })).not.toBeNull();
    expect(filterError({ ...NO_FILTERS, date_from: "2026-10-21", date_to: "2026-10-21" })).toBeNull();
  });
});

describe("mockFilter", () => {
  const rows = [
    row({ time: "2026-10-19T10:00:00+05:00", clinic_id: 1 }),
    row({ time: "2026-10-20T10:00:00+05:00", clinic_id: 2, role: "patient", result: "failure" }),
    row({ time: "2026-10-21T10:00:00+05:00", clinic_id: null, role: null, user: null, result: "failure" }),
  ];

  it("filters by clinic, role, result and inclusive dates like the API", () => {
    expect(mockFilter(rows, { ...NO_FILTERS, clinic_id: 2 })).toHaveLength(1);
    expect(mockFilter(rows, { ...NO_FILTERS, role: "doctor" })).toHaveLength(1);
    expect(mockFilter(rows, { ...NO_FILTERS, result: "failure" })).toHaveLength(2);
    expect(mockFilter(rows, { ...NO_FILTERS, date_from: "2026-10-20", date_to: "2026-10-20" })).toHaveLength(1);
    expect(mockFilter(rows, NO_FILTERS)).toHaveLength(3);
  });
});

describe("toCsv", () => {
  it("has the API's columns and quotes cells that need it", () => {
    const text = toCsv(EVENT_COLUMNS, [{ ...row({}), object_type: 'a,"b"', user: null }]);
    expect(text.split("\n")[0]).toBe("time,user,role,action,object_type,result");
    expect(text.split("\n")[1]).toBe('2026-10-21T14:40:00+05:00,,doctor,sign_in,"a,""b""",success');
    expect(toCsv(LOGIN_COLUMNS, []).trim()).toBe("time,user,role,result");
  });
});

describe("labels", () => {
  it("translate every known action and object, and keep an unknown one", () => {
    for (const text of [...Object.values(ACTION_TEXT), ...Object.values(OBJECT_TEXT)]) expect(text).toMatch(/[А-Яа-я]/);
    expect(actionText("something_new")).toBe("something_new");
    expect(objectText(null)).toBe("—");
  });
});

describe("demo journal", () => {
  it("holds no names or clinical words, only pseudonyms", async () => {
    const rows = await journal("events", NO_FILTERS);
    expect(rows.length).toBeGreaterThan(0);
    for (const r of rows) {
      expect(r.user === null || /^u-[0-9a-f]{10}$/.test(r.user)).toBe(true);
      expect(Object.keys(r).sort()).toEqual([...EVENT_COLUMNS].sort());
    }
    const logins = await journal("logins", NO_FILTERS);
    expect(logins.every((r) => r.action === "sign_in")).toBe(true);
  });
});
