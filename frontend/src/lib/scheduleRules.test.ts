import { describe, expect, it } from "vitest";
import { formatTime, mealOf, MEALS, minimumIntervalMinutes, parseTime, presetTimes, violations, type Meal } from "./scheduleRules";
import { addDays, courseEnd, courseText, daysBetween, intakesOn, weekday, type ScheduleOut } from "./schedules";

const t = (...values: string[]) => values.map((v) => parseTime(v)!);

describe("schedule rules (the same as backend/app/scheduling.py)", () => {
  it("parses and formats times", () => {
    expect(parseTime("08:30")).toBe(510);
    expect(parseTime("24:00")).toBeNull();
    expect(parseTime("8:30")).toBeNull();
    expect(formatTime(510)).toBe("08:30");
  });

  it("every preset keeps every rule", () => {
    for (const meal of MEALS) {
      for (let n = 1; n <= 6; n++) {
        const times = presetTimes({ ingredient: "metformin", timesPerDay: n, meal });
        if (times) expect(violations({ ingredient: "metformin", timesPerDay: n, meal }, times)).toEqual([]);
      }
    }
  });

  it("gives the backend's times for common regimens", () => {
    expect(presetTimes({ ingredient: "metformin", timesPerDay: 2, meal: "with_meal" })!.map(formatTime)).toEqual(["08:00", "19:00"]);
    expect(presetTimes({ ingredient: "ibuprofen", timesPerDay: 3, meal: "after_meal" })!.map(formatTime)).toEqual(["08:30", "13:30", "19:30"]);
    // Naproxen needs 6 hours: four times a day cannot keep it.
    expect(presetTimes({ ingredient: "naproxen", timesPerDay: 4, meal: "any" })).toBeNull();
  });

  it("checks the interval also over midnight", () => {
    expect(minimumIntervalMinutes("cetirizine", 2)).toBe(360);
    expect(violations({ ingredient: "cetirizine", timesPerDay: 2, meal: "any" }, t("08:00", "20:00"))).toEqual([]);
    expect(violations({ ingredient: "cetirizine", timesPerDay: 2, meal: "any" }, t("23:00", "02:00"))[0]).toMatch("6 ч");
  });

  it("checks the count, duplicates and the meal relation", () => {
    const item = { ingredient: "omeprazole", timesPerDay: 2, meal: "before_meal" as Meal };
    expect(violations(item, t("07:30"))[0]).toMatch("Назначено 2");
    expect(violations(item, t("07:30", "18:30"))).toEqual([]);
    expect(violations(item, t("07:30", "20:00")).join()).toMatch("до еды");
    expect(violations({ ingredient: "x", timesPerDay: 1, meal: "bedtime" }, t("20:00"))).toHaveLength(1);
  });

  it("understands the intake conditions the backend understands", () => {
    expect(mealOf("после еды")).toBe("after_meal");
    expect(mealOf(null)).toBe("any");
    expect(mealOf("перед сном")).toBe("bedtime");
    expect(mealOf("запивать молоком")).toBeNull();
  });
});

describe("schedule dates", () => {
  const schedule: ScheduleOut = {
    id: 1,
    patient_id: 1,
    status: "draft",
    start_date: "2026-10-30",
    approved_at: null,
    blocking_alerts: [],
    items: [
      { id: 1, prescription_id: 1, drug: "azithromycin", dose_mg: 500, meal: "any", times: ["08:00"], start_date: "2026-10-30", end_date: "2026-11-01" },
      { id: 2, prescription_id: 2, drug: "paracetamol", dose_mg: 500, meal: "after_meal", times: ["08:30", "19:30"], start_date: "2026-10-30", end_date: "2026-11-03" },
    ],
  };

  it("counts days and weekdays across months", () => {
    expect(addDays("2026-10-30", 3)).toBe("2026-11-02");
    expect(daysBetween("2026-10-30", "2026-11-03")).toBe(4);
    expect(weekday("2026-10-21")).toBe("ср");
    expect(courseEnd(schedule)).toBe("2026-11-03");
    expect(courseText("2026-10-30", "2026-11-03")).toBe("30 октября — 3 ноября");
    expect(courseText("2026-10-20", "2026-10-26")).toBe("20 — 26 октября");
  });

  it("lists the intakes of a day in time order and leaves finished courses out", () => {
    expect(intakesOn(schedule, "2026-10-31").map((i) => `${i.time} ${i.item.drug} ${i.dayOfCourse}/${i.courseDays}`)).toEqual([
      "08:00 azithromycin 2/3",
      "08:30 paracetamol 2/5",
      "19:30 paracetamol 2/5",
    ]);
    expect(intakesOn(schedule, "2026-11-02").map((i) => i.item.drug)).toEqual(["paracetamol", "paracetamol"]);
  });
});
