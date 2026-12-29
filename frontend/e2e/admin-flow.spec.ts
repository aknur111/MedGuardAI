import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";

// The administrator's flow in the browser (MED-49): counts per clinic, the doctors of a
// clinic, switching a doctor's access off and on, and both journals with filters and
// CSV export. Runs on the demo data and on the real API.

const api = process.env.E2E_MODE === "api";
const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
const password = process.env.E2E_PASSWORD ?? "demo-pass-123";

// In the synthetic data the therapist of the third clinic is doctor9 (data/generate_synthetic.py).
const target = api
  ? { clinic: "Учебная клиника «Гамма»", specialty: "Терапевт", login: "doctor9" }
  : { clinic: "Демо-клиника № 3", specialty: "Терапевт", login: "" };

async function nav(page: Page, name: string) {
  await page.getByRole("navigation", { name: "Разделы" }).getByRole("link", { name }).click();
}

test("the administrator sees counts, switches a doctor off and on, and reads the journals", async ({ page, request }) => {
  let doctorName = "";

  await test.step("sign in and see only counts", async () => {
    await page.goto("/login");
    await page.getByText("Администратор", { exact: true }).click();
    await page.getByLabel("Логин или ИИН").fill("admin");
    await page.getByLabel("Пароль", { exact: true }).fill(api ? password : "demo");
    await page.getByRole("button", { name: "Войти" }).click();
    await expect(page.getByRole("heading", { name: "Обзор использования" })).toBeVisible();
    await expect(page.getByText("клиник пользуются MedGuard")).toBeVisible();
    await expect(page.getByLabel("Счётчики")).toContainText("3");
  });

  await test.step("open a clinic and switch a doctor's access off", async () => {
    await page.getByRole("button", { name: new RegExp(target.clinic) }).click();
    const doctors = page.getByRole("region", { name: `Врачи: ${target.clinic}` });
    const row = doctors.getByRole("row").filter({ hasText: target.specialty }).first();
    doctorName = (await row.getByRole("cell").nth(1).textContent()) ?? "";
    const toggle = row.getByRole("switch");
    await expect(toggle).toHaveAttribute("aria-checked", "true");
    await toggle.click();
    await row.getByRole("button", { name: "Отключить" }).click();
    await expect(row.getByRole("switch")).toHaveAttribute("aria-checked", "false");
    await expect(doctors.getByText(/активны \d+/)).toBeVisible();
  });

  if (api) {
    await test.step("a switched-off doctor cannot sign in (FR-44)", async () => {
      const answer = await request.post(`${apiUrl}/auth/login`, { data: { login: target.login, password } });
      expect(answer.status()).toBe(401);
    });
  }

  await test.step("switch the access back on", async () => {
    const row = page
      .getByRole("region", { name: `Врачи: ${target.clinic}` })
      .getByRole("row")
      .filter({ hasText: doctorName });
    await row.getByRole("switch").click();
    await expect(row.getByRole("switch")).toHaveAttribute("aria-checked", "true");
  });

  await test.step("the event journal shows both switches, without names", async () => {
    await nav(page, "Журнал событий");
    await expect(page.getByRole("heading", { name: "Журнал событий" })).toBeVisible();
    const journal = page.getByRole("region", { name: "Журнал событий" });
    await journal.getByRole("button", { name: "Администраторы" }).click();
    await expect(journal.getByText("Доступ отключён").first()).toBeVisible();
    await expect(journal.getByText("Доступ включён").first()).toBeVisible();
    await expect(journal).not.toContainText(doctorName);
    await expect(journal.getByRole("cell", { name: "Врач", exact: true })).toHaveCount(0);
  });

  await test.step("the login journal filters failures and exports the same columns", async () => {
    await nav(page, "Журнал входов");
    const journal = page.getByRole("region", { name: "Журнал входов" });
    await journal.getByRole("button", { name: "Ошибки" }).click();
    await expect(journal.getByText("вход не выполнен").first()).toBeVisible();
    await expect(journal.getByText("успешно", { exact: true })).toHaveCount(0);

    await journal.getByLabel("С даты").fill("2030-01-02");
    await journal.getByLabel("По дату").fill("2030-01-01");
    await expect(journal.getByRole("alert")).toContainText("позже");
    await expect(page.getByRole("button", { name: "Выгрузить CSV" })).toBeDisabled();
    await journal.getByRole("button", { name: "Сбросить фильтры" }).click();
    await journal.getByRole("button", { name: "Ошибки" }).click();
    await expect(journal.getByText("вход не выполнен").first()).toBeVisible();
    await expect(journal.getByText("Загружаем…")).toHaveCount(0);

    const shown = await journal.locator("tbody tr").count();
    const [file] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Выгрузить CSV" }).click(),
    ]);
    expect(file.suggestedFilename()).toBe("login-journal.csv");
    const lines = (await readFile((await file.path()) as string, "utf8")).trim().split("\n");
    expect(lines[0]).toBe("time,user,role,result");
    expect(lines.slice(1).every((line) => line.endsWith(",failure"))).toBe(true);
    if (shown < 50) expect(lines.length - 1).toBe(shown);
  });
});
