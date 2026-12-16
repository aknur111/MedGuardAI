// Small helpers for Russian text on the screens.

export function initials(name: string): string {
  const parts = name.split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts[1]?.[0] ?? "")).toUpperCase();
}

// "1 год", "3 года", "5 лет", "11 лет", "21 год".
export function yearsWord(n: number): string {
  const last = n % 10;
  const lastTwo = n % 100;
  if (lastTwo >= 11 && lastTwo <= 14) return "лет";
  if (last === 1) return "год";
  if (last >= 2 && last <= 4) return "года";
  return "лет";
}

export function ageOn(birthDate: string, today: string): number {
  const [by, bm, bd] = birthDate.split("-").map(Number);
  const [ty, tm, td] = today.split("-").map(Number);
  return ty - by - (tm < bm || (tm === bm && td < bd) ? 1 : 0);
}

export function ageText(birthDate: string, today: string): string {
  const age = ageOn(birthDate, today);
  return `${age} ${yearsWord(age)}`;
}

// "Аружан Тлеубаева" -> "Аружан Т."
export function shortName(fullName: string): string {
  const [first, last] = fullName.split(/\s+/);
  return last ? `${first} ${last[0]}.` : first;
}

// Case and ё/е do not matter, the same as the backend search (docs/patient-list.md).
export function normalise(text: string): string {
  return text.toLocaleLowerCase("ru").replaceAll("ё", "е");
}

// "через 12 минут", "через 1 час 5 минут".
export function minutesWord(n: number): string {
  const last = n % 10;
  const lastTwo = n % 100;
  if (lastTwo >= 11 && lastTwo <= 14) return "минут";
  if (last === 1) return "минуту";
  if (last >= 2 && last <= 4) return "минуты";
  return "минут";
}
