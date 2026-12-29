import { describe, expect, it } from "vitest";
import { ageOn, ageText, initials, minutesWord, normalise, shortName, yearsWord } from "./text";

describe("text helpers", () => {
  it("chooses the right form of «год»", () => {
    const forms = [1, 2, 4, 5, 11, 12, 14, 20, 21, 22, 25, 101, 111].map((n) => `${n} ${yearsWord(n)}`);
    expect(forms).toEqual([
      "1 год", "2 года", "4 года", "5 лет", "11 лет", "12 лет", "14 лет",
      "20 лет", "21 год", "22 года", "25 лет", "101 год", "111 лет",
    ]);
  });

  it("chooses the right form of «минута»", () => {
    expect([1, 3, 5, 11, 12, 21].map(minutesWord)).toEqual(["минуту", "минуты", "минут", "минут", "минут", "минуту"]);
  });

  it("counts the age before and after the birthday", () => {
    expect(ageOn("2006-03-14", "2026-10-21")).toBe(20);
    expect(ageOn("2006-10-22", "2026-10-21")).toBe(19);
    expect(ageOn("2006-10-21", "2026-10-21")).toBe(20);
    expect(ageText("1982-07-02", "2026-10-21")).toBe("44 года");
  });

  it("makes initials and short names", () => {
    expect(initials("Аружан Тлеубаева")).toBe("АТ");
    expect(initials("Администратор")).toBe("А");
    expect(shortName("Аружан Тлеубаева")).toBe("Аружан Т.");
    expect(shortName("Аружан")).toBe("Аружан");
  });

  it("normalises case and ё", () => {
    expect(normalise("Ёлдыз ЁЖИК")).toBe("елдыз ежик");
  });
});
