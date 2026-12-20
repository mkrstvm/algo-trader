import { expect, test } from "@playwright/test";

import { mockApi } from "./mockApi";

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test("computer: the watchlist beside today's picks, and a row opens the stock", async ({
  page,
}) => {
  await page.goto("/");
  const aside = page.getByRole("complementary", { name: "Watchlist" });
  await expect(aside.getByRole("link", { name: /RELIANCE/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Pullback in an uptrend" })).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Strategies" }),
  ).toBeVisible();

  await aside.getByRole("link", { name: /RELIANCE/ }).click();
  await expect(
    page.getByRole("main").getByRole("heading", { name: "RELIANCE", level: 1 }),
  ).toBeVisible();
  await expect(page.getByRole("table", { name: "Day by day" })).toBeVisible();
  // The watchlist stays beside the stock page.
  await expect(aside.getByRole("link", { name: /RELIANCE/ })).toBeVisible();
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(1280);
});
