import { labels, tr } from "@/lib/i18n";
// The hard rules of an intake schedule, the same as backend/app/scheduling.py (FR-33):
// the prescribed number of intakes a day, a minimum interval also over midnight, the
// relation to meals. The screen checks an edit with them before sending it; the backend
// checks it again. Times are minutes after midnight.

export type Meal = "any" | "before_meal" | "with_meal" | "after_meal" | "empty_stomach" | "bedtime";

export const MEALS: Meal[] = ["any", "before_meal", "with_meal", "after_meal", "empty_stomach", "bedtime"];

export const MEAL_LABEL: Record<Meal, string> = labels({
  any: "в любое время",
  before_meal: "до еды",
  with_meal: "во время еды",
  after_meal: "после еды",
  empty_stomach: "натощак",
  bedtime: "на ночь",
});

// Breakfast, lunch and dinner assumed for every patient in this version.
export const MEAL_TIMES = [8 * 60, 13 * 60, 19 * 60];
const DAY = 24 * 60;

const SUBSTANCE_INTERVAL_HOURS: Record<string, number> = { paracetamol: 4, ibuprofen: 4, diclofenac: 4, naproxen: 6 };

const PRESETS: Record<Meal, Record<number, string[]>> = {
  any: {
    1: ["08:00"],
    2: ["08:00", "20:00"],
    3: ["08:00", "14:00", "20:00"],
    4: ["08:00", "12:00", "16:00", "20:00"],
    5: ["06:00", "10:00", "14:00", "18:00", "22:00"],
  },
  before_meal: { 1: ["07:30"], 2: ["07:30", "18:30"], 3: ["07:30", "12:30", "18:30"] },
  with_meal: { 1: ["08:00"], 2: ["08:00", "19:00"], 3: ["08:00", "13:00", "19:00"] },
  after_meal: { 1: ["08:30"], 2: ["08:30", "19:30"], 3: ["08:30", "13:30", "19:30"] },
  empty_stomach: {
    1: ["07:00"],
    2: ["07:00", "22:00"],
    3: ["07:00", "16:00", "22:00"],
    4: ["07:00", "11:00", "16:00", "21:00"],
  },
  bedtime: { 1: ["22:00"] },
};

// The texts the backend understands as a meal relation; anything else must be chosen.
const PHRASES: Record<Meal, string[]> = {
  before_meal: ["before_meal", "before food", "before meals", "до еды", "перед едой"],
  with_meal: ["with_meal", "with food", "with meals", "во время еды"],
  after_meal: ["after_meal", "after food", "after meals", "после еды"],
  empty_stomach: ["empty_stomach", "on an empty stomach", "натощак"],
  bedtime: ["bedtime", "at bedtime", "before sleep", "на ночь", "перед сном"],
  any: ["any", ""],
};

export function mealOf(intakeCondition: string | null): Meal | null {
  const text = (intakeCondition ?? "").trim().toLocaleLowerCase("ru");
  return MEALS.find((meal) => PHRASES[meal].includes(text)) ?? null;
}

export function parseTime(value: string): number | null {
  const match = /^(\d{2}):(\d{2})$/.exec(value);
  if (!match) return null;
  const [hours, minutes] = [Number(match[1]), Number(match[2])];
  return hours > 23 || minutes > 59 ? null : hours * 60 + minutes;
}

export function formatTime(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

export function minimumIntervalMinutes(ingredient: string, timesPerDay: number): number {
  const general = Math.floor(Math.floor(DAY / timesPerDay) / 2);
  return Math.max(general, (SUBSTANCE_INTERVAL_HOURS[ingredient] ?? 0) * 60);
}

function keepsMeal(minute: number, meal: Meal): boolean {
  if (meal === "any") return true;
  if (meal === "bedtime") return minute >= 21 * 60;
  if (meal === "before_meal") return MEAL_TIMES.some((eaten) => eaten - minute >= 15 && eaten - minute <= 60);
  if (meal === "with_meal") return MEAL_TIMES.some((eaten) => Math.abs(minute - eaten) <= 15);
  if (meal === "after_meal") return MEAL_TIMES.some((eaten) => minute - eaten >= 15 && minute - eaten <= 60);
  return MEAL_TIMES.every((eaten) => eaten - minute >= 60 || minute - eaten >= 120);
}

export type RuleItem = { ingredient: string; timesPerDay: number; meal: Meal };

// Every rule the daily times break, in Russian; empty when they keep all of them.
export function violations(item: RuleItem, times: number[]): string[] {
  const problems: string[] = [];
  if (times.length !== item.timesPerDay) problems.push(tr("Назначено {0} приёма в день, указано {1}", item.timesPerDay, times.length));
  if (times.some((minute) => minute < 0 || minute >= DAY)) return [...problems, tr("Время вне суток")];
  const ordered = [...times].sort((a, b) => a - b);
  if (new Set(ordered).size !== ordered.length) problems.push(tr("Два приёма в одно время"));
  const minimum = minimumIntervalMinutes(item.ingredient, item.timesPerDay);
  if (ordered.length > 1) {
    const gaps = ordered.slice(1).map((minute, i) => minute - ordered[i]);
    gaps.push(DAY - ordered[ordered.length - 1] + ordered[0]);
    if (Math.min(...gaps) < minimum) problems.push(tr("Между приёмами нужно не меньше {0} ч", minimum / 60));
  }
  for (const minute of ordered) {
    if (!keepsMeal(minute, item.meal)) problems.push(tr("{0} не подходит: {1}", formatTime(minute), MEAL_LABEL[item.meal]));
  }
  return problems;
}

// The generated times, as the backend makes them; null when they cannot keep the rules.
export function presetTimes(item: RuleItem): number[] | null {
  const preset = PRESETS[item.meal][item.timesPerDay];
  let times: number[];
  if (preset) times = preset.map((value) => parseTime(value)!);
  else if (item.meal === "any" && item.timesPerDay >= 6) {
    const step = DAY / item.timesPerDay;
    times = Array.from({ length: item.timesPerDay }, (_, n) => (2 * 60 + Math.round(step * n)) % DAY).sort((a, b) => a - b);
  } else return null;
  return violations(item, times).length === 0 ? times : null;
}
