import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { oneList, openSession } from "../marketFixtures";
import { renderAt, stubApi } from "../test-utils";
import { funded, pnlDays } from "../tradingFixtures";
import { pnlSummary } from "./DayPnlPage";

describe("Day-by-day P&L", () => {
  it("summarises in words and lists each day", async () => {
    stubApi({
      "GET /api/market/session": openSession,
      "GET /api/watchlists": oneList,
      "GET /api/savings": funded,
      "GET /api/portfolio/days": pnlDays,
    });
    renderAt("/portfolio/days");
    const table = await screen.findByRole("table", { name: "Day by day" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual(["Date", "P&L that day", "Value at close"]);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("18 Dec 2026");
    expect(rows[0]).toHaveTextContent("+₹152.00");
    expect(rows[0]).toHaveTextContent("₹5,00,345.00");
    expect(rows[1]).toHaveTextContent("−₹109.00");
    expect(
      screen.getAllByText(/Over 3 trading days your P&L was \+₹43\.00\./).length,
    ).toBeGreaterThan(0);
  });

  it("names the best and worst days", () => {
    expect(pnlSummary(pnlDays)).toBe(
      "Over 3 trading days your P&L was +₹43.00. Best day 18 Dec 2026: +₹152.00. Worst day 17 Dec 2026: −₹109.00.",
    );
    expect(pnlSummary([])).toBe("No trading days yet.");
  });
});
