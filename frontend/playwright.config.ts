import { defineConfig, devices } from "@playwright/test";

// End-to-end test of the doctor's flow (MED-38, NFR-17).
//
// E2E_MODE=demo (default): the app with its demo data, no backend needed.
// E2E_MODE=api: the app against a running backend (NEXT_PUBLIC_API_URL) with the
// synthetic data and the model stand-in (e2e/fake_ollama.py); see e2e/README.md.
// The backend allows the origin http://localhost:3000 by default (CORS_ORIGINS).
// E2E_VIDEO=1 records a video of every test, slowed down so it can be watched.

const mode = process.env.E2E_MODE === "api" ? "api" : "demo";
const port = Number(process.env.E2E_PORT ?? 3000);
const video = process.env.E2E_VIDEO === "1";

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${port}`,
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 900 },
    timezoneId: "Asia/Almaty",
    locale: "ru-RU",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: video ? { mode: "on", size: { width: 1440, height: 900 } } : "retain-on-failure",
    launchOptions: video ? { slowMo: Number(process.env.E2E_SLOWMO ?? 600) } : {},
  },
  webServer: {
    // A production build, as the users get it.
    command: `npm run build && npx next start -p ${port}`,
    url: `http://localhost:${port}/login`,
    timeout: 240_000,
    reuseExistingServer: !process.env.CI,
    env: {
      NEXT_PUBLIC_USE_MOCKS: mode === "api" ? "false" : "true",
      NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000",
      NEXT_TELEMETRY_DISABLED: "1",
    },
  },
});
