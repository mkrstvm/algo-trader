import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { oneList, openSession, relianceDays, relianceStock } from "../marketFixtures";
import { Status, renderAt, stubApi } from "../test-utils";

function urls(fetchMock: ReturnType<typeof stubApi>): string[] {
  return fetchMock.mock.calls.map((c) => String(c[0]));
}

beforeEach(() => {
  // "Today" is 18 Dec 2026 in India, so a price from 11:42 am needs no date.
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-18T06:30:00Z"));
});
afterEach(() => vi.useRealTimers());

const routes = {
  "GET /api/market/session": openSession,
  "GET /api/stocks/RELIANCE": relianceStock(),
  "GET /api/stocks/RELIANCE/days": relianceDays,
  "GET /api/watchlists": oneList,
};

describe("Stock page", () => {
  it("shows the price, change and when it's from", async () => {
    stubApi(routes);
    renderAt("/stocks/RELIANCE");
    expect(await screen.findByRole("heading", { name: "RELIANCE", level: 1 })).toBeInTheDocument();
    expect(screen.getByText("Reliance Industries Ltd.")).toBeInTheDocument();
    expect(screen.getByText("₹1,284.50", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("▲ +₹15.20 (+1.2%)")).toBeInTheDocument();
    expect(screen.getByText("up ₹15.20, up 1.2%")).toBeInTheDocument();
    expect(screen.getByText("Delayed · as of 11:42 am")).toBeInTheDocument();
    const stats = screen.getByRole("region", { name: "Today and the past year" });
    const expected: [string, string][] = [
      ["Open", "₹1,270.00"],
      ["High", "₹1,290.00"],
      ["Low", "₹1,268.00"],
      ["Previous close", "₹1,269.30"],
      ["52-week low", "₹1,115.00"],
      ["52-week high", "₹1,608.00"],
    ];
    for (const [label, value] of expected) {
      expect(within(stats).getByText(label).parentElement).toHaveTextContent(value);
    }
    expect(
      await screen.findByRole("button", { name: "Add to watchlist (RELIANCE)" }),
    ).toBeInTheDocument();
  });

  it("switches the chart range", async () => {
    const fetchMock = stubApi(routes);
    renderAt("/stocks/RELIANCE");
    const range = await screen.findByRole("radiogroup", { name: "Chart range" });
    expect(within(range).getByRole("radio", { name: "1M" })).toBeChecked();
    expect(
      await screen.findByText(/^Close went from ₹1,240.50 on 18 Nov 2026/),
    ).toBeInTheDocument();
    await userEvent.click(within(range).getByRole("radio", { name: "Today" }));
    await waitFor(() => expect(urls(fetchMock)).toContain("/api/stocks/RELIANCE?range=1d"));
  });

  it("lists days newest first with today so far", async () => {
    const fetchMock = stubApi(routes);
    renderAt("/stocks/RELIANCE");
    const table = await screen.findByRole("table", { name: "Day by day" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("18 Dec 2026");
    expect(rows[0]).toHaveTextContent("so far");
    expect(rows[0]).toHaveTextContent("₹1,284.50");
    expect(rows[0]).toHaveTextContent("+₹15.20");
    expect(rows[0]).toHaveTextContent("+1.2%");
    expect(rows[1]).toHaveTextContent("17 Dec 2026");
    expect(rows[1]).toHaveTextContent("−₹10.90");
    expect(rows[1]).not.toHaveTextContent("so far");
    expect(rows[2]).toHaveTextContent("–");
    expect(urls(fetchMock)).toContain("/api/stocks/RELIANCE/days?limit=30");
    // All three days are shown: there is nothing more to load.
    expect(screen.queryByRole("button", { name: "Show more days" })).not.toBeInTheDocument();
  });

  it("loads up to a year of days on request", async () => {
    const month = Array.from({ length: 30 }, (_, i) => ({
      date: new Date(Date.UTC(2026, 10, 1 + i)).toISOString().slice(0, 10),
      close: 1200 + i,
      change: 1,
      change_pct: 0.001,
      so_far: false,
    })).reverse();
    const fetchMock = stubApi({ ...routes, "GET /api/stocks/RELIANCE/days": month });
    renderAt("/stocks/RELIANCE");
    await userEvent.click(await screen.findByRole("button", { name: "Show more days" }));
    await waitFor(() => expect(urls(fetchMock)).toContain("/api/stocks/RELIANCE/days?limit=250"));
  });

  it("says when history is loading", async () => {
    stubApi({
      ...routes,
      "GET /api/stocks/RELIANCE": relianceStock("1m", {
        history_loading: true,
        points: [],
        week52_low: null,
        week52_high: null,
      }),
      "GET /api/stocks/RELIANCE/days": [],
    });
    renderAt("/stocks/RELIANCE");
    expect(await screen.findByText("Loading price history…")).toBeInTheDocument();
  });

  it("shows the API's message for an unknown stock", async () => {
    stubApi({
      ...routes,
      "GET /api/stocks/NOPE": new Status(404, { detail: "NOPE isn't in the Nifty 500." }),
      "GET /api/stocks/NOPE/days": new Status(404, { detail: "NOPE isn't in the Nifty 500." }),
    });
    renderAt("/stocks/NOPE");
    expect(await screen.findByRole("alert")).toHaveTextContent("NOPE isn't in the Nifty 500.");
  });

  it("dates a price from an earlier day", async () => {
    vi.setSystemTime(new Date("2026-12-21T04:00:00Z")); // Monday 9:30 am
    stubApi(routes);
    renderAt("/stocks/RELIANCE");
    expect(await screen.findByText("Delayed · as of 11:42 am, 18 Dec 2026")).toBeInTheDocument();
  });
});
