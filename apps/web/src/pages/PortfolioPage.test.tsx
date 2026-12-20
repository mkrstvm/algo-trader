import type { PortfolioOut } from "@algo-trader/api-client";
import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { oneList, openSession } from "../marketFixtures";
import { renderAt, stubApi } from "../test-utils";
import { funded, portfolioOut, relianceHolding } from "../tradingFixtures";

const base = {
  "GET /api/market/session": openSession,
  "GET /api/watchlists": oneList,
  "GET /api/savings": funded,
  "GET /api/trading/settings": { squareoff_at: "15:20" },
};

describe("Portfolio page", () => {
  it("shows the summary tiles and the savings line", async () => {
    stubApi({ ...base, "GET /api/portfolio": portfolioOut });
    renderAt("/portfolio");
    expect(await screen.findByRole("heading", { name: "Portfolio", level: 1 })).toBeInTheDocument();
    // The first match is the tile; the table header comes later.
    const tile = (label: string) => screen.getAllByText(label)[0]?.parentElement;
    expect(await screen.findByText("Invested")).toBeInTheDocument();
    expect(tile("Invested")).toHaveTextContent("₹12,500.00");
    expect(tile("Current value")).toHaveTextContent("₹12,845.00");
    expect(tile("P&L")).toHaveTextContent("▲ +₹345.00 (+2.76%)");
    expect(tile("P&L")).toHaveTextContent("gain of ₹345.00");
    expect(tile("Today's P&L")).toHaveTextContent("+₹152.00");
    expect(tile("Realised from sales")).toHaveTextContent("₹0.00");
    expect(tile("Charges paid")).toHaveTextContent("₹1.90");
    expect(tile("Overall")).toHaveTextContent("+₹343.10");
    expect(screen.getByText(/Savings available/)).toHaveTextContent("₹4,87,500.00");
  });

  it("lists holdings, each linking to its stock page", async () => {
    stubApi({ ...base, "GET /api/portfolio": portfolioOut });
    renderAt("/portfolio");
    const table = await screen.findByRole("table", { name: "Holdings" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual(["Stock", "Shares", "Avg cost", "Price", "Value", "P&L", "Today"]);
    const row = within(table).getAllByRole("row")[1] as HTMLElement;
    expect(row).toHaveTextContent("10");
    expect(row).toHaveTextContent("₹1,250.00");
    expect(row).toHaveTextContent("₹1,284.50");
    expect(row).toHaveTextContent("₹12,845.00");
    expect(within(row).getByRole("link", { name: /RELIANCE/ })).toHaveAttribute(
      "href",
      "/stocks/RELIANCE",
    );
    expect(screen.queryByRole("table", { name: "Intraday" })).toBeNull();
  });

  it("lists intraday shares apart, with the square-off time", async () => {
    const withIntraday: PortfolioOut = {
      ...portfolioOut,
      intraday: [{ ...relianceHolding, product: "MIS", shares: 3 }],
    };
    stubApi({ ...base, "GET /api/portfolio": withIntraday });
    renderAt("/portfolio");
    const table = await screen.findByRole("table", { name: "Intraday" });
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("3");
    expect(await screen.findByText("Sells at 3:20 pm")).toBeInTheDocument();
  });

  it("explains an empty portfolio", async () => {
    const empty: PortfolioOut = {
      summary: {
        ...portfolioOut.summary,
        invested_paise: 0,
        current_paise: 0,
        available_paise: 0,
      },
      holdings: [],
      intraday: [],
    };
    stubApi({ ...base, "GET /api/portfolio": empty });
    renderAt("/portfolio");
    expect(
      await screen.findByText(
        /You don’t hold any shares yet\. Find a stock in your watchlist or Strategies and tap Buy\. Add practice money in Savings first\./,
      ),
    ).toBeInTheDocument();
  });
});
