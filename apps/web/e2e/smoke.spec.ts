import { expect, test, type Page } from "@playwright/test";

import {
  backtestDone,
  barsFor,
  idleStatus,
  listItem,
  pullbackRun,
  pullbackStrategy,
  qualityStrategy,
  today,
} from "../src/fixtures";
import { daytraderSkills, emptyState, runOf } from "../src/daytraderFixtures";

// A long report line, to prove the report wraps instead of scrolling sideways.
const clockRun = runOf({
  id: 3,
  stdout:
    "IST 2026-12-17 19:33 (Thursday): NSE closed, after the close.\n" +
    "Close: CAS stocks (with F&O contracts) trade continuously to 15:15, then the closing auction 15:15-15:35; non-CAS stocks trade to 15:30.\n",
});

// A long name and a 6-digit price, to prove nothing scrolls sideways on a 393 px screen.
const longPick = {
  ...(pullbackRun.picks[1] as (typeof pullbackRun.picks)[number]),
  rank: 3,
  symbol: "LONGNAME.NS",
  name: "Very Long Industrial Holdings and Infrastructure Development Corporation Ltd.",
  price: 125000.5,
};
const run = { ...pullbackRun, picks: [...pullbackRun.picks, longPick] };
const screens = { ...today, screens: [run, ...today.screens.slice(1)] };

/** Mock every /api call. Backtests: a start makes one run "running"; the next poll finds it done. */
async function mockApi(page: Page) {
  let backtests: unknown[] = [];
  let startedPolls = 0;
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const key = `${req.method()} ${path}`;
    const json = (body: unknown, status = 200) => route.fulfill({ status, json: body });

    if (key === "GET /api/screens/today") return json(screens);
    if (key === `GET /api/screens/runs/${run.run_id}`) return json(run);
    if (key === "POST /api/screens/run") return json(run);
    if (key === "GET /api/strategies") return json([pullbackStrategy, qualityStrategy]);
    if (key === "GET /api/market/status") return json(idleStatus);
    if (path.startsWith("/api/market/bars/")) {
      const symbol = decodeURIComponent(path.split("/").at(-1) ?? "");
      return json(barsFor(symbol, "Alpha Industries"));
    }
    if (key === "GET /api/plugins") {
      return json({
        data_sources: [{ id: "yahoo", name: "Yahoo Finance" }],
        strategies: [pullbackStrategy, qualityStrategy].map(({ id, name }) => ({ id, name })),
        brokers: [],
      });
    }
    if (key === "POST /api/backtests") {
      backtests = [{ ...listItem(backtestDone), status: "running", headline: null }];
      return json({ id: backtestDone.id, status: "running" }, 202);
    }
    if (key === "GET /api/backtests") {
      if (backtests.length && ++startedPolls > 1) backtests = [listItem(backtestDone)];
      return json(backtests);
    }
    if (key === `GET /api/backtests/${backtestDone.id}`) return json(backtestDone);
    if (key === "GET /api/daytrader/skills") return json(daytraderSkills);
    if (key === "GET /api/daytrader/state") return json(emptyState);
    if (key === "GET /api/daytrader/runs") return json([]);
    if (key === "POST /api/daytrader/runs") return json({ id: 3, status: "running" }, 202);
    if (key === "GET /api/daytrader/runs/3") return json(clockRun);
    return json({ detail: `No mock for ${key}` }, 404);
  });
}

/**
 * Every screen: no sideways scroll, and the disclaimer is on it. Compare with the device width,
 * not innerWidth: mobile Chrome widens the layout viewport to fit content that overflows.
 */
async function checkLayout(page: Page) {
  const device = page.viewportSize()?.width ?? 0;
  const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(device).toBeGreaterThan(0);
  expect(scrollWidth).toBeLessThanOrEqual(device);
  await expect(page.getByText(/Experiment, not investment advice/)).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test("Today → tap a pick → detail with chart", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Pullback in an uptrend" })).toBeVisible();
  await expect(page.getByText("₹1,25,001")).toBeVisible();
  await checkLayout(page);

  await page.getByRole("link", { name: /Alpha Industries/ }).tap();
  await expect(page.getByRole("heading", { name: "Alpha Industries", level: 1 })).toBeVisible();
  await expect(page.getByRole("img", { name: /Adjusted close went from/ })).toBeVisible();
  await expect(page.locator(".recharts-line-curve")).toHaveCount(3);
  await checkLayout(page);

  await page.goto(`/runs/${run.run_id}/LONGNAME.NS`);
  await expect(page.getByRole("heading", { name: longPick.name, level: 1 })).toBeVisible();
  await checkLayout(page);
});

test("Strategies → edit RSI max → Run now", async ({ page }) => {
  await page.goto("/strategies");
  await checkLayout(page);
  await page.getByRole("link", { name: /Pullback in an uptrend/ }).tap();

  const rsiMax = page.getByLabel("RSI at most");
  await rsiMax.fill("45");
  await expect(page.getByRole("row", { name: /RSI between 30 and 45/ })).toBeVisible();
  const sent = page.waitForRequest("**/api/screens/run");
  await page.getByRole("button", { name: "Run now" }).tap();
  expect((await sent).postDataJSON()).toMatchObject({ params: { rsi_max: 45 } });
  await expect(
    page.getByRole("region", { name: "Result" }).getByRole("link", { name: /Alpha Industries/ }),
  ).toBeVisible();
  await checkLayout(page);
});

test("Backtests → start → done → chart", async ({ page }) => {
  await page.goto("/backtests");
  await expect(page.getByText("No backtests yet.")).toBeVisible();
  await checkLayout(page);

  await page.getByRole("button", { name: "Start backtest" }).tap();
  const item = page.getByRole("list", { name: "Backtests" }).getByRole("link");
  await expect(item).toContainText("Running");
  await expect(item).toContainText("Done", { timeout: 10_000 });

  await item.tap();
  await expect(page.getByRole("region", { name: "Results" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Starting from 100 on/ })).toBeVisible();
  await expect(page.getByText(/survivorship bias/)).toBeVisible();
  await checkLayout(page);
});

test("Plugins", async ({ page }) => {
  await page.goto("/plugins");
  await expect(page.getByText("Yahoo Finance", { exact: true })).toBeVisible();
  await expect(page.getByText("Phase 2, not available yet")).toBeVisible();
  await checkLayout(page);
});

test("the manifest loads with its icons", async ({ page, request }) => {
  await page.goto("/");
  const href = await page.locator('link[rel="manifest"]').getAttribute("href");
  const manifest = (await (await request.get(href ?? "")).json()) as {
    icons: { src: string; sizes: string }[];
  };
  expect(manifest.icons.map((i) => i.sizes).sort()).toEqual(["192x192", "512x512"]);
  for (const icon of manifest.icons) {
    const res = await request.get(icon.src);
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toBe("image/png");
  }
  const touch = await page.locator('link[rel="apple-touch-icon"]').getAttribute("href");
  expect((await request.get(touch ?? "")).status()).toBe(200);
});

test("Day trader → Alerts → Market clock → the report", async ({ page }) => {
  await page.goto("/daytrader");
  await expect(page.getByRole("heading", { name: "Day trader" })).toBeVisible();
  await expect(page.getByText("Paper only")).toBeVisible();
  await checkLayout(page);

  await page.getByRole("link", { name: /Alerts Watches the stop/ }).tap();
  await expect(page.getByRole("heading", { name: "Alerts" })).toBeVisible();
  await page.getByRole("radio", { name: /Market clock/ }).check();
  await page.getByRole("button", { name: "Run" }).tap();
  await expect(page.getByText(/NSE closed, after the close/)).toBeVisible();
  await expect(page.getByText("Done")).toBeVisible();
  await checkLayout(page);
});
