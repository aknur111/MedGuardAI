import { expect, test, type Locator, type Page } from "@playwright/test";

// The doctor's whole flow in the browser (MED-38, NFR-17): sign in, open a patient,
// write the visit, confirm what was found, check medicines, decide on the alerts and
// make the intake schedule. The same steps run on the demo data and on the real API.

const api = process.env.E2E_MODE === "api";

// A synthetic patient of doctor1's clinic with an allergy to penicillins
// (data/generate_synthetic.py --seed 42 --patients 200), or the demo patient.
const scenario = api
  ? { login: "doctor1", password: process.env.E2E_PASSWORD ?? "demo-pass-123", patient: "Омаров Руслан" }
  : { login: "a.serikkyzy", password: "demo", patient: "Аружан Тлеубаева" };

async function finding(page: Page, text: string): Promise<Locator> {
  const card = page.getByRole("listitem").filter({ hasText: text }).filter({ has: page.getByRole("button") });
  await expect(card.first()).toBeVisible();
  return card.first();
}

function column(page: Page, title: string): Locator {
  return page.locator("section").filter({ has: page.getByRole("heading", { name: new RegExp(`^${title}`) }) });
}

async function propose(page: Page, query: string, regimen: { dose: string; times: string; days: string; intake?: string }) {
  await page.getByRole("button", { name: "Найти препарат" }).click();
  const dialog = page.getByRole("dialog", { name: "Найти препарат" });
  await dialog.getByLabel("Название препарата").fill(query);
  await dialog.getByRole("listitem").getByRole("button").first().click();
  await dialog.getByLabel("Доза, мг").fill(regimen.dose);
  await dialog.getByLabel("Раз в день").fill(regimen.times);
  await dialog.getByLabel("Дней").fill(regimen.days);
  if (regimen.intake) await dialog.getByLabel("Условия приёма").selectOption(regimen.intake);
  await dialog.getByRole("button", { name: "Проверить" }).click();
  await expect(dialog).toBeHidden();
}

test("a doctor goes from sign-in to an approved intake schedule", async ({ page }) => {
  await test.step("sign in as a doctor", async () => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Добро пожаловать" })).toBeVisible();
    await page.getByText("Врач", { exact: true }).click();
    await page.getByLabel("Логин или ИИН").fill(scenario.login);
    await page.getByLabel("Пароль", { exact: true }).fill(scenario.password);
    await page.getByRole("button", { name: "Войти" }).click();
    await expect(page).toHaveURL(/\/doctor$/);
    await expect(page.getByRole("heading", { name: /^Добрый день/ })).toBeVisible();
  });

  await test.step("find the patient in the list and start the visit", async () => {
    await page.getByRole("navigation", { name: "Разделы" }).getByRole("link", { name: "Пациенты" }).click();
    await page.getByLabel("Найти пациента").fill(scenario.patient);
    const row = page.getByRole("button", { name: new RegExp(scenario.patient.split(" ")[0]) }).first();
    await row.click();
    const card = page.getByRole("complementary", { name: "Карточка пациента" });
    await expect(card.getByRole("heading", { name: scenario.patient })).toBeVisible();
    await expect(card).toContainText(/пеницилл/i);
    await card.getByRole("link", { name: "Начать приём" }).click();
    await expect(page.getByRole("heading", { name: "Запись приёма" })).toBeVisible();
    // The same patient, not another one with the same id in other data (MED-27 review).
    await expect(page.getByRole("region", { name: "Запись приёма" }).getByText(scenario.patient, { exact: true })).toBeVisible();
  });

  await test.step("write the visit and let MedGuard read it", async () => {
    await page.getByRole("button", { name: "Боль в горле" }).click();
    await page
      .getByLabel("Жалобы", { exact: true })
      .fill("Боль в горле, температура 38,5 третий день. Принимал ибупрофен 400 мг. Аллергия на пенициллин, крапивница.");
    await page.getByLabel("Температура, °C", { exact: true }).fill("38,5");
    await page.getByLabel("Осмотр", { exact: true }).fill("зев гиперемирован, налёты на миндалинах");
    await page.getByLabel("Диагноз", { exact: true }).fill("острый тонзиллит");
    await page.getByRole("button", { name: "Разобрать запись" }).click();
    await expect(page.getByRole("heading", { name: "Что мы нашли" })).toBeVisible({ timeout: 30_000 });
  });

  await test.step("confirm, change or remove every finding", async () => {
    const save = page.getByRole("button", { name: "Подтвердить и проверить" });
    // Nothing unconfirmed is saved (FR-18).
    await expect(save).toBeDisabled();

    await (await finding(page, "налёты на миндалинах")).getByRole("button", { name: "Убрать" }).click();

    const ibuprofen = await finding(page, "ибупрофен");
    await ibuprofen.getByRole("button", { name: "Изменить" }).click();
    await ibuprofen.getByLabel("Доза и частота").fill("400 мг по требованию");
    await ibuprofen.getByRole("button", { name: "Сохранить" }).click();
    await expect(page.getByRole("region", { name: /^Найдено/ }).getByText("400 мг по требованию")).toBeVisible();
    await expect(save).toBeDisabled();

    await page.getByRole("button", { name: "Подтвердить все" }).click();
    await expect(save).toBeEnabled();
    await save.click();
    await expect(page.getByRole("heading", { name: "Приём сохранён" })).toBeVisible();
    await expect(page.getByText(/убрано 1/)).toBeVisible();
  });

  await test.step("check medicines: an allergy is caught, a safe one is not", async () => {
    await page.getByRole("button", { name: "Проверить назначение" }).click();
    await expect(page.getByRole("heading", { name: "Результат проверки" })).toBeVisible();

    await propose(page, "Флемоксин", { dose: "500", times: "3", days: "7" });
    await expect(column(page, "Нельзя").getByRole("heading", { name: "Амоксициллин" })).toBeVisible();

    await propose(page, "Сумамед", { dose: "500", times: "1", days: "3" });
    await expect(page.getByRole("heading", { name: "Азитромицин" })).toBeVisible();
    await expect(column(page, "Нельзя").getByRole("heading", { name: "Азитромицин" })).toHaveCount(0);
  });

  await test.step("accept the risk only with a comment", async () => {
    const amoxicillin = page.locator("article").filter({ has: page.getByRole("heading", { name: "Амоксициллин" }) });
    await amoxicillin.getByRole("button", { name: "Принять риск…" }).click();
    const accept = amoxicillin.getByRole("button", { name: "Принять риск", exact: true });
    await expect(accept).toBeDisabled();
    await amoxicillin.getByRole("textbox").fill("   ");
    await expect(accept).toBeDisabled();
    await amoxicillin.getByRole("textbox").fill("Кожная проба отрицательная, аллерголог разрешил");
    await accept.click();
    await expect(amoxicillin.getByText(/Риск принят: «Кожная проба отрицательная/)).toBeVisible();
    // A critical medicine stays visible in its column after the decision (FR-27).
    await expect(column(page, "Нельзя").getByRole("heading", { name: "Амоксициллин" })).toBeVisible();

    // Answer whatever else waits for a decision, so that the schedule can be approved.
    for (const card of await page.locator("article").filter({ has: page.getByRole("button", { name: /Принять риск…|С обоснованием…/ }) }).all()) {
      await card.getByRole("button", { name: /Принять риск…|С обоснованием…/ }).click();
      await card.getByRole("textbox").fill("Польза выше риска, контроль через 3 дня");
      await card.getByRole("button", { name: "Принять риск", exact: true }).click();
      await expect(card.getByText(/Риск принят/)).toBeVisible();
    }
  });

  await test.step("make the schedule, move a time within the rules and approve it", async () => {
    await page.getByRole("button", { name: "Составить расписание" }).click();
    await expect(page.getByRole("heading", { name: "Составить расписание" })).toBeVisible();
    await page.getByRole("button", { name: "Составить", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Расписание приёма" })).toBeVisible();
    await expect(page.getByText("черновик", { exact: true })).toBeVisible();

    await page.getByRole("button", { name: /Амоксициллин 500 мг/ }).first().click();
    const first = page.getByLabel("Приём 1");
    await first.fill("12:30");
    await expect(page.getByText(/Между приёмами нужно не меньше/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Сохранить время" })).toBeDisabled();
    await first.fill("07:00");
    await expect(page.getByText("Правила соблюдены.")).toBeVisible();
    await page.getByRole("button", { name: "Сохранить время" }).click();
    await expect(page.getByRole("button", { name: /Амоксициллин 500 мг/ }).first()).toContainText("07:00");

    await page.getByRole("button", { name: "Утвердить и отправить пациенту" }).click();
    await expect(page.getByText("утверждено", { exact: true })).toBeVisible();
    await expect(page.getByText("Отправлено пациенту")).toBeVisible();
  });
});
