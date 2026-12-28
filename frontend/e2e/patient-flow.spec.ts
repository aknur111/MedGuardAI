import { expect, test, type Page } from "@playwright/test";

// The patient's flow in the browser (MED-48): register, fill the history, book a doctor,
// cancel the booking, see the medicines. Runs on the demo data and on the real API.

const api = process.env.E2E_MODE === "api";
const run = Date.now().toString().slice(-7);

async function nav(page: Page, name: string) {
  await page.getByRole("navigation", { name: "Разделы" }).getByRole("link", { name }).click();
}

test("a new patient registers, fills the history, books and cancels a visit", async ({ page }) => {
  let started = 0;

  await test.step("register in one short form", async () => {
    await page.goto("/login");
    await page.getByRole("link", { name: "Создать профиль пациента" }).click();
    await expect(page.getByRole("heading", { name: "Создайте профиль" })).toBeVisible();
    started = Date.now();
    const form = page.getByRole("form", { name: "Создайте профиль" });

    await form.getByRole("button", { name: "Продолжить" }).click();
    await expect(form.getByText("Введите фамилию и имя")).toBeVisible();

    await form.getByLabel("ФИО", { exact: true }).fill(`Тестова Айжан ${run.slice(-3)}`);
    await form.getByLabel("Дата рождения", { exact: true }).fill("2004-05-17");
    await form.getByText("Женский", { exact: true }).click();
    await form.getByLabel("Телефон", { exact: true }).fill(`+7 707 ${run}`);
    await form.getByLabel("Логин", { exact: true }).fill(`e2e.patient.${run}`);
    await form.getByLabel("Пароль", { exact: true }).fill("e2e-password-1");
    await form.getByLabel(/Я согласен/).check();
    await form.getByRole("button", { name: "Продолжить" }).click();

    await expect(page.getByRole("heading", { name: "Моя история" })).toBeVisible();
    // FR-04 acceptance: a profile in at most 3 minutes; the scripted form takes seconds.
    expect(Date.now() - started).toBeLessThan(3 * 60_000);
  });

  await test.step("add history entries; each shows its label and date", async () => {
    await expect(page.getByText(/Профиль создан/)).toBeVisible();
    await page.getByRole("button", { name: "Аллергия", exact: true }).click();
    await page.getByLabel("Название", { exact: true }).fill("Пенициллин");
    await page.getByLabel("Подробности", { exact: true }).fill("крапивница");
    await page.getByRole("button", { name: "Добавить", exact: true }).click();
    await expect(page.getByRole("region", { name: "Аллергии" }).getByText("Пенициллин")).toBeVisible();

    await page.getByRole("button", { name: "Лекарство", exact: true }).click();
    await page.getByLabel("Название", { exact: true }).fill("Цетиризин 10 мг");
    await page.getByRole("button", { name: "Добавить", exact: true }).click();

    const allergies = page.getByRole("region", { name: "Аллергии" });
    const entry = allergies.getByRole("listitem").filter({ hasText: "Пенициллин" });
    await expect(entry).toContainText("со слов пациента");
    await expect(entry).toContainText(/записано \d{2}\.\d{2}\.\d{4}/);

    const medicines = page.getByRole("region", { name: "Принимаю сейчас" });
    await medicines.getByRole("button", { name: "Убрать: Цетиризин 10 мг" }).click();
    await expect(medicines.getByText("Цетиризин 10 мг")).toHaveCount(0);
  });

  let doctor = "";
  let time = "";
  await test.step("book a free time with a doctor", async () => {
    await nav(page, "Записаться");
    await expect(page.getByRole("heading", { name: "Записаться на приём" })).toBeVisible();
    const slot = page.getByRole("region", { name: "Врачи и время" }).getByRole("button", { name: /, \d{2}:\d{2}$/ }).first();
    await expect(slot).toBeVisible();
    [doctor, time] = (await slot.getAttribute("aria-label"))!.split(", ");
    await slot.click();
    await expect(page.getByRole("complementary", { name: "Ваша запись" })).toContainText(doctor);
    await page.getByRole("button", { name: "Записаться", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Вы записаны" })).toBeVisible();
  });

  await test.step("see the booking and cancel it", async () => {
    await page.getByRole("link", { name: "Мои записи" }).first().click();
    const upcoming = page.getByRole("region", { name: "Предстоящие" });
    const card = upcoming.getByRole("article").filter({ hasText: doctor }).filter({ hasText: time });
    await expect(card).toBeVisible();
    await card.getByRole("button", { name: "Отменить запись" }).click();
    await card.getByRole("button", { name: "Да, отменить" }).click();
    await expect(card).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Прошедшие и отменённые" })).toContainText("отменена");
  });

  await test.step("only an approved schedule is shown", async () => {
    await nav(page, "Лекарства");
    await expect(page.getByRole("heading", { name: "Мои лекарства" })).toBeVisible();
    if (api) {
      // A new patient has no approved schedule (or the patient view API is not there yet).
      await expect(page.getByText(/Утверждённого расписания нет|Расписание скоро появится/)).toBeVisible();
    } else {
      // The demo patient has an approved schedule and a draft with ibuprofen: only the first is shown.
      await expect(page.getByText(/Омепразол 20 мг/)).toBeVisible();
      await expect(page.getByText(/Ибупрофен/)).toHaveCount(0);
    }
  });
});
