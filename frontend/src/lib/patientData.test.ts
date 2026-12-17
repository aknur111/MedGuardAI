import { describe, expect, it } from "vitest";
import { normalisePhone, registerErrors } from "./patientData";

describe("registration checks (the backend's rules)", () => {
  it("normalises Kazakhstan numbers like the backend", () => {
    expect(normalisePhone("8 701 555 12 34")).toBe("+77015551234");
    expect(normalisePhone("+7 (701) 555-12-34")).toBe("+77015551234");
    expect(normalisePhone("12345")).toBeNull();
    expect(normalisePhone("+7 701 555 12 34 доб")).toBeNull();
  });

  const ok = { full_name: "Тлеубаева Аружан", birth_date: "2006-03-14", sex: "f" as const, phone: "+7 701 555 12 34", login: "a.tleubaeva", password: "long-enough", consent: true };

  it("accepts a filled form", () => {
    expect(registerErrors(ok, "2026-12-17")).toEqual({});
  });

  it("names every problem", () => {
    const errors = registerErrors({ ...ok, full_name: " ", birth_date: "2027-01-01", phone: "1", login: "аб", password: "short", consent: false }, "2026-12-17");
    expect(Object.keys(errors).sort()).toEqual(["birth_date", "consent", "full_name", "login", "password", "phone"]);
  });
});
