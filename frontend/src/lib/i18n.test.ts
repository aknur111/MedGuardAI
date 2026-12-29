import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import ts from "typescript";
import { describe, expect, it } from "vitest";
import { EN } from "./en";
import { labels, plural, translate } from "./i18n";

const CYRILLIC = /[А-Яа-яЁё]/;
const SRC = join(__dirname, "..");

function files(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((d) =>
    d.isDirectory() ? files(join(dir, d.name)) : /\.tsx?$/.test(d.name) && !d.name.includes(".test.") ? [join(dir, d.name)] : [],
  );
}

// The labels the screens show: the text of every t()/tr() call, every Russian string in
// a component or page, and every Russian string inside labels(...) in src/lib.
// Demo data (mock*.ts) is content, not labels, and stays Russian.
function labelsInCode(): Map<string, string> {
  const found = new Map<string, string>();
  for (const file of files(SRC)) {
    if (/lib[\\/](en|i18n|mock\w*)\.ts$/.test(file)) continue;
    const ui = /[\\/](components|app)[\\/]/.test(file);
    const source = ts.createSourceFile(file, readFileSync(file, "utf8"), ts.ScriptTarget.Latest, true, file.endsWith("x") ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
    const visit = (node: ts.Node, inLabels: boolean): void => {
      if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) {
        const name = node.expression.text;
        const first = node.arguments[0];
        if ((name === "t" || name === "tr") && first && ts.isStringLiteralLike(first)) found.set(first.text, file);
        if (name === "plural") return; // its own Russian and English forms
        if (name === "labels") return node.forEachChild((child) => visit(child, true));
      }
      if (ts.isStringLiteralLike(node) && CYRILLIC.test(node.text) && (ui || inLabels)) found.set(node.text, file);
      node.forEachChild((child) => visit(child, inLabels));
    };
    visit(source, false);
  }
  return found;
}

describe("English labels", () => {
  const inCode = labelsInCode();

  it("exist for every label of the screens", () => {
    const missing = [...inCode].filter(([text]) => !(text in EN)).map(([text, file]) => `${text}  (${file.replace(SRC, "src")})`);
    expect(missing).toEqual([]);
  });

  it("are English and keep the placeholders", () => {
    for (const [ru, en] of Object.entries(EN)) {
      if (ru === "Русский") continue; // the name of the language stays in Russian
      expect(en, ru).not.toMatch(CYRILLIC);
      expect([...en.matchAll(/\{\d\}/g)].map(String).sort(), ru).toEqual([...ru.matchAll(/\{\d\}/g)].map(String).sort());
    }
  });
});

describe("translate", () => {
  it("returns the Russian text in Russian and the English one in English, with values", () => {
    expect(translate("ru", "Врачи: {0}", "Альфа")).toBe("Врачи: Альфа");
    expect(translate("en", "Врачи: {0}", "Альфа")).toBe("Doctors: Альфа");
  });

  it("falls back to the Russian text when a label has no English entry", () => {
    expect(translate("en", "Совсем новая надпись")).toBe("Совсем новая надпись");
  });
});

describe("plural", () => {
  it("uses three Russian forms and two English ones", () => {
    const forms: [string, string, string] = ["день", "дня", "дней"];
    expect([1, 2, 5, 11, 21, 22, 25].map((n) => plural(n, forms, ["day", "days"], "ru"))).toEqual(["день", "дня", "дней", "дней", "день", "дня", "дней"]);
    expect([1, 2, 21].map((n) => plural(n, forms, ["day", "days"], "en"))).toEqual(["day", "days", "days"]);
  });
});

describe("labels", () => {
  it("leaves values that are not Russian text as they are", () => {
    const table = labels({ href: "/doctor", nav: [{ label: "Главная", href: "/doctor" }] });
    expect(table.href).toBe("/doctor");
    expect(table.nav[0].label).toBe("Главная"); // tests run with the Russian default
    expect(table.nav.map((item) => item.href)).toEqual(["/doctor"]);
  });
});
