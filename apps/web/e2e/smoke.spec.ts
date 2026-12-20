import { expect, test, type Page } from "@playwright/test";

import { longPick, mockApi, run } from "./mockApi";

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

test("Strategies → tap a pick → detail with chart", async ({ page }) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Strategies" })
    .tap();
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

test("More → Day trader → Alerts → Market clock → the report", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "More" }).tap();
  await page.getByRole("link", { name: "Day trader" }).tap();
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

test("Watchlist: search ABB → Add → open it → day by day", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Watchlist", level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: /RELIANCE/ })).toBeVisible();
  await checkLayout(page);

  await page.getByRole("searchbox", { name: "Search stocks to add" }).fill("abb");
  await page.getByRole("button", { name: "Add ABB to My watchlist" }).tap();
  const rows = page.getByRole("list", { name: "Stocks in this watchlist" });
  await expect(rows.getByRole("link", { name: /ABB/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Added ✓" })).toBeDisabled();

  await rows.getByRole("link", { name: /ABB/ }).tap();
  await expect(page.getByRole("heading", { name: "ABB", level: 1 })).toBeVisible();
  await expect(page.getByRole("table", { name: "Day by day" })).toBeVisible();
  await expect(page.getByText("₹5,120.00").first()).toBeVisible();
  await checkLayout(page);
});

test("Strategies: add a pick to the watchlist", async ({ page }) => {
  await page.goto("/picks");
  await page.getByRole("button", { name: "Add to watchlist (ALPHA)" }).tap();
  await expect(page.getByText("In watchlist ✓").first()).toBeVisible();
  await checkLayout(page);
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Watchlist" })
    .tap();
  await expect(page.getByRole("link", { name: /ALPHA/ })).toBeVisible();
});

test("Savings → add ₹1,00,000 → buy 10 RELIANCE → Portfolio and Orders", async ({ page }) => {
  await page.goto("/savings");
  await expect(page.getByRole("heading", { name: "Savings", level: 1 })).toBeVisible();
  await checkLayout(page);
  await page.getByRole("button", { name: "Add ₹1,00,000" }).tap();
  const balance = page.getByText("Balance", { exact: true }).locator("..");
  await expect(balance).toContainText("₹1,00,000.00");
  await expect(page.getByRole("table", { name: "History" })).toContainText("Added");
  await checkLayout(page);

  await page.goto("/");
  await page.getByRole("searchbox", { name: "Search stocks to add" }).fill("rel");
  await page
    .getByRole("list", { name: "Search results" })
    .getByRole("link", { name: /RELIANCE/ })
    .tap();
  await expect(page.getByRole("heading", { name: "RELIANCE", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Buy", exact: true }).tap();
  const ticket = page.getByRole("form", { name: "Buy RELIANCE" });
  await ticket.getByLabel("Shares").fill("10");
  await expect(ticket.getByText(/^Cost ≈ ₹12,845\.00/)).toBeVisible();
  await checkLayout(page);
  await ticket.getByRole("button", { name: "Buy 10 shares" }).tap();
  await expect(ticket.getByRole("status")).toContainText("Done: bought 10 RELIANCE at ₹1,284.50.");

  const tabs = page.getByRole("navigation", { name: "Main" });
  await tabs.getByRole("link", { name: "Portfolio" }).tap();
  const holdings = page.getByRole("table", { name: "Holdings" });
  await expect(holdings).toContainText("RELIANCE");
  await expect(holdings.getByRole("row").nth(1)).toContainText("10");
  await checkLayout(page);

  await tabs.getByRole("link", { name: "Orders" }).tap();
  const done = page.getByRole("list", { name: "Done and cancelled orders" });
  await expect(done).toContainText("Buy 10 RELIANCE");
  await expect(done).toContainText("Done");
  await checkLayout(page);

  await page.goto("/portfolio/days");
  await expect(page.getByRole("table", { name: "Day by day" })).toBeVisible();
  await checkLayout(page);
  await page.goto("/trading-settings");
  await expect(page.getByLabel("Square-off time")).toHaveValue("15:20");
  await checkLayout(page);
});
