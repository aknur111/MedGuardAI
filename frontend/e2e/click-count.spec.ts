import { expect, test, type Locator, type Page } from "@playwright/test";
import { writeFileSync } from "node:fs";

// MED-51, NFR-12: how many clicks the main doctor flow takes from the patient list:
// open the patient, record the visit, check a medicine, decide. Typing does not count;
// a click into a text field is counted apart from a click on a button or link.
// Demo data. The counts are written to test-results/click-count.json and reported in
// docs/usability/results.md. Measured in MED-51: 9 clicks for a safe medicine, 11 when a
// risk is accepted, against the NFR-12 target of 6. The limits below keep the flow from
// getting longer unnoticed; lower them when the flow is shortened.

test.skip(process.env.E2E_MODE === "api", "runs on the demo data");

type Log = { step: string; target: string; field: boolean }[];

async function track(page: Page): Promise<Log> {
  const log: Log = [];
  await page.exposeFunction("__countClick", (target: string, field: boolean) => log.push({ step: "", target, field }));
  await page.addInitScript(() => {
    document.addEventListener(
      "click",
      (event) => {
        if (!event.isTrusted) return;
        const el = (event.target as HTMLElement).closest("button, a, input, textarea, select, label, [role=button]") as HTMLElement | null;
        if (!el) return;
        const field = ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) && !["radio", "checkbox"].includes((el as HTMLInputElement).type);
        const name = el.getAttribute("aria-label") || el.textContent?.trim().slice(0, 40) || el.tagName;
        (window as unknown as { __countClick: (t: string, f: boolean) => void }).__countClick(name, field);
      },
      true,
    );
  });
  return log;
}

async function typeInto(field: Locator, text: string) {
  await field.click();
  await field.press("ControlOrMeta+a");
  await field.pressSequentially(text);
}

function summary(log: Log) {
  return { actions: log.filter((c) => !c.field).length, fields: log.filter((c) => c.field).length, clicks: log.map((c) => `${c.field ? "field" : "click"}: ${c.target}`) };
}

async function signInAndOpenList(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Логин или ИИН").fill("demo");
  await page.getByLabel("Пароль", { exact: true }).fill("demo");
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page).toHaveURL(/\/doctor$/);
  await page.getByRole("navigation", { name: "Разделы" }).getByRole("link", { name: "Пациенты" }).click();
  await expect(page.getByLabel("Найти пациента")).toBeVisible();
}

// Open the patient, record the visit and confirm the findings, open the check.
async function visitUpToCheck(page: Page) {
  await page.getByRole("button", { name: /Аружан/ }).first().click();
  await page.getByRole("complementary", { name: "Карточка пациента" }).getByRole("link", { name: "Начать приём" }).click();
  await typeInto(page.getByLabel("Жалобы", { exact: true }), "Боль в горле, температура 38,5 третий день. Аллергия на пенициллин.");
  await typeInto(page.getByLabel("Диагноз", { exact: true }), "острый тонзиллит");
  await page.getByRole("button", { name: "Разобрать запись" }).click();
  await expect(page.getByRole("heading", { name: "Что мы нашли" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Подтвердить все" }).click();
  await page.getByRole("button", { name: "Подтвердить и проверить" }).click();
  await page.getByRole("button", { name: "Проверить назначение" }).click();
  await expect(page.getByRole("heading", { name: "Результат проверки" })).toBeVisible();
}

async function propose(page: Page, query: string, dose: string) {
  await page.getByRole("button", { name: "Найти препарат" }).click();
  const dialog = page.getByRole("dialog", { name: "Найти препарат" });
  await dialog.getByLabel("Название препарата").pressSequentially(query); // the field has focus already
  await dialog.getByRole("listitem").getByRole("button").first().click();
  await typeInto(dialog.getByLabel("Доза, мг"), dose);
  await dialog.getByRole("button", { name: "Проверить" }).click();
  await expect(dialog).toBeHidden();
}

const results: Record<string, ReturnType<typeof summary>> = {};

test.afterAll(() => {
  writeFileSync("test-results/click-count.json", JSON.stringify(results, null, 2));
});

test("a safe medicine: no decision needed", async ({ page }) => {
  const log = await track(page);
  await signInAndOpenList(page);
  log.length = 0;
  await visitUpToCheck(page);
  await propose(page, "Сумамед", "500");
  await expect(page.getByRole("heading", { name: "Азитромицин" })).toBeVisible();
  results.safe = summary(log);
  expect(results.safe.actions).toBeLessThanOrEqual(9);
});

test("a medicine with an allergy: the doctor accepts the risk", async ({ page }) => {
  const log = await track(page);
  await signInAndOpenList(page);
  log.length = 0;
  await visitUpToCheck(page);
  await propose(page, "Флемоксин", "500");
  const card = page.locator("article").filter({ has: page.getByRole("heading", { name: "Амоксициллин" }) });
  await card.getByRole("button", { name: "Принять риск…" }).click();
  await typeInto(card.getByRole("textbox"), "Кожная проба отрицательная");
  await card.getByRole("button", { name: "Принять риск", exact: true }).click();
  await expect(card.getByText(/Риск принят/)).toBeVisible();
  results.risk = summary(log);
  expect(results.risk.actions).toBeLessThanOrEqual(11);
});
