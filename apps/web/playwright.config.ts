import { defineConfig, devices } from "@playwright/test";

// Smoke tests of the built app on `vite preview`. The API is mocked per test with page.route
// (e2e/mockApi.ts), so no backend is needed. The phone tests run in Chromium with an iPhone 15
// viewport and touch; the computer test at 1280 x 800.
const PORT = 4174;

export default defineConfig({
  testDir: "e2e",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "iphone-chromium",
      testMatch: "smoke.spec.ts",
      use: { ...devices["iPhone 15"], browserName: "chromium" },
    },
    {
      name: "desktop-chromium",
      testMatch: "desktop.spec.ts",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } },
    },
  ],
  webServer: {
    command: `pnpm build && pnpm preview --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
