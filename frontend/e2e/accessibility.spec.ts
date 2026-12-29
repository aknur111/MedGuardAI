import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// MED-50 (FR-46, NFR-13): the main screens in Russian and English pass the WCAG 2.1 AA
// checks of axe (contrast, names of controls, labels), the main flows work with the
// keyboard alone, and switching the language keeps what was typed. Demo data only.

test.skip(process.env.E2E_MODE === "api", "runs on the demo data");

const SCREENS: Record<string, string[]> = {
  doctor: ["/doctor", "/doctor/patients", "/doctor/visit", "/doctor/prescriptions", "/doctor/schedule"],
  patient: ["/patient", "/patient/history", "/patient/booking", "/patient/medicines"],
  administrator: ["/admin", "/admin/logins", "/admin/events"],
};
const ROLE_NAME = { doctor: "Врач", patient: "Пациент", administrator: "Администратор" } as const;

async function signIn(page: Page, role: keyof typeof ROLE_NAME) {
  await page.goto("/login");
  await page.getByText(ROLE_NAME[role], { exact: true }).click();
  await page.getByLabel("Логин или ИИН").fill("demo");
  await page.getByLabel("Пароль", { exact: true }).fill("demo");
  await page.getByRole("button", { name: "Войти" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
}

async function audit(page: Page, where: string, problems: string[]) {
  // Let loading text and fades settle before measuring colours.
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(600);
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  for (const v of result.violations) {
    for (const node of v.nodes.slice(0, 6)) {
      const data = node.any[0]?.data as { fgColor?: string; bgColor?: string; contrastRatio?: number } | undefined;
      const detail = v.id === "color-contrast" && data ? ` (${data.fgColor} on ${data.bgColor}: ${data.contrastRatio})` : "";
      problems.push(`${where}: ${v.id} — ${node.target.join(" ")}${detail}`);
    }
  }
}

// Presses Tab until the control has focus, so the test fails if it cannot be reached.
async function tabTo(page: Page, target: ReturnType<Page["locator"]>, limit = 25) {
  for (let i = 0; i < limit; i += 1) {
    if (await target.evaluate((el) => el === document.activeElement)) return;
    await page.keyboard.press("Tab");
  }
  await expect(target).toBeFocused();
}

for (const lang of ["ru", "en"] as const) {
  test(`the screens pass the WCAG 2.1 AA checks in ${lang}`, async ({ page }) => {
    test.setTimeout(240_000);
    const problems: string[] = [];
    const chooseLang = () => page.evaluate((value) => window.localStorage.setItem("medguard.lang", value), lang);
    for (const path of ["/login", "/register"]) {
      await page.goto(path);
      await chooseLang();
      await page.reload();
      await audit(page, `${lang} ${path}`, problems);
    }
    for (const role of Object.keys(SCREENS) as (keyof typeof ROLE_NAME)[]) {
      // Sign in with the Russian labels, then switch to the language under test.
      await page.evaluate(() => {
        window.sessionStorage.clear();
        window.localStorage.setItem("medguard.lang", "ru");
      });
      await signIn(page, role);
      await chooseLang();
      for (const path of SCREENS[role]) {
        await page.goto(path);
        await audit(page, `${lang} ${path}`, problems);
      }
    }
    expect(problems, problems.join("\n")).toEqual([]);
  });
}

test("switching the language keeps what was typed", async ({ page }) => {
  await page.goto("/register");
  const form = page.getByRole("form", { name: "Создайте профиль" });
  await form.getByLabel("ФИО", { exact: true }).fill("Тестова Айжан");
  await form.getByLabel("Телефон", { exact: true }).fill("+7 707 123 45 67");

  await page.getByRole("button", { name: /English/ }).click();
  const english = page.getByRole("form", { name: "Create a profile" });
  await expect(english).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(english.getByLabel("Full name", { exact: true })).toHaveValue("Тестова Айжан");
  await expect(english.getByLabel("Phone", { exact: true })).toHaveValue("+7 707 123 45 67");

  await page.getByRole("button", { name: /Русский/ }).click();
  await expect(form.getByLabel("ФИО", { exact: true })).toHaveValue("Тестова Айжан");

  // The choice is remembered on the next visit.
  await page.getByRole("button", { name: /English/ }).click();
  await page.goto("/login");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
});

test("the main flows work with the keyboard alone", async ({ page }) => {
  // Sign in as a patient: Tab to the role choice, arrows pick the role, Enter submits.
  await page.goto("/login");
  await tabTo(page, page.getByRole("radio", { name: "Врач" }));
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Пациент" })).toBeChecked();
  await tabTo(page, page.getByLabel("Логин или ИИН"));
  await page.keyboard.type("demo");
  await tabTo(page, page.getByLabel("Пароль", { exact: true }));
  await page.keyboard.type("demo");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Мои записи" })).toBeVisible();

  // Add an allergy to the history.
  await tabTo(page, page.getByRole("navigation", { name: "Разделы" }).getByRole("link", { name: "Моя история" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Моя история" })).toBeVisible();
  await tabTo(page, page.getByRole("button", { name: "Аллергия", exact: true }));
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByLabel("Название", { exact: true }));
  await page.keyboard.type("Пыльца берёзы");
  await tabTo(page, page.getByRole("button", { name: "Добавить", exact: true }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Аллергии" }).getByText("Пыльца берёзы")).toBeVisible();

  // Book the first free time.
  await tabTo(page, page.getByRole("navigation", { name: "Разделы" }).getByRole("link", { name: "Записаться" }), 60);
  await page.keyboard.press("Enter");
  const firstTime = page.getByRole("region", { name: "Врачи и время" }).getByRole("button", { name: /, \d{2}:\d{2}$/ }).first();
  await expect(firstTime).toBeVisible();
  await tabTo(page, firstTime, 60);
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByRole("button", { name: "Записаться", exact: true }), 60);
  await page.keyboard.press("Enter");
  await expect(page.getByText(/Вы записаны/).first()).toBeVisible();
});

test("the doctor's visit and check work with the keyboard alone", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/login");
  await tabTo(page, page.getByLabel("Логин или ИИН")); // «Врач» is chosen by default
  await page.keyboard.type("demo");
  await page.keyboard.press("Tab");
  await page.keyboard.type("demo");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: /^Добрый день/ })).toBeVisible();

  // Find the patient and start the visit.
  await tabTo(page, page.getByRole("navigation", { name: "Разделы" }).getByRole("link", { name: "Пациенты" }));
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByLabel("Найти пациента"), 40);
  await page.keyboard.type("Тлеубаева");
  await tabTo(page, page.getByRole("button", { name: /Аружан/ }).first(), 40);
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByRole("complementary", { name: "Карточка пациента" }).getByRole("link", { name: "Начать приём" }), 40);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Запись приёма" })).toBeVisible();

  // Write the note and let MedGuard read it.
  await tabTo(page, page.getByLabel("Жалобы", { exact: true }), 60);
  await page.keyboard.type("Боль в горле, температура 38,5. Принимал ибупрофен 400 мг. Аллергия на пенициллин.");
  await tabTo(page, page.getByLabel("Диагноз", { exact: true }), 60);
  await page.keyboard.type("острый тонзиллит");
  await tabTo(page, page.getByRole("button", { name: "Разобрать запись" }), 60);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Что мы нашли" })).toBeVisible({ timeout: 30_000 });
  await tabTo(page, page.getByRole("button", { name: "Подтвердить все" }), 80);
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByRole("button", { name: "Подтвердить и проверить" }), 80);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Приём сохранён" })).toBeVisible();

  // Check a medicine: the search opens, takes the regimen and closes with the keyboard.
  await tabTo(page, page.getByRole("button", { name: "Проверить назначение" }), 60);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Результат проверки" })).toBeVisible();
  await tabTo(page, page.getByRole("button", { name: "Найти препарат" }), 60);
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Найти препарат" });
  await tabTo(page, dialog.getByLabel("Название препарата"));
  await page.keyboard.type("Флемоксин");
  await tabTo(page, dialog.getByRole("listitem").getByRole("button").first());
  await page.keyboard.press("Enter");
  for (const [label, value] of [["Доза, мг", "500"], ["Раз в день", "3"], ["Дней", "7"]]) {
    await tabTo(page, dialog.getByLabel(label));
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.type(value);
  }
  await tabTo(page, dialog.getByRole("button", { name: "Проверить" }));
  await page.keyboard.press("Enter");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("heading", { name: "Амоксициллин" })).toBeVisible();

  // Escape closes the search without a choice.
  await tabTo(page, page.getByRole("button", { name: "Найти препарат" }), 60);
  await page.keyboard.press("Enter");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});
