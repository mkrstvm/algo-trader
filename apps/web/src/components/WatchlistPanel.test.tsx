import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  abbHit,
  abbQuote,
  oneList,
  openSession,
  relianceQuote,
  tcsQuote,
  twoLists,
} from "../marketFixtures";
import { FULL_LIST, fakeWatchlists, renderAt, setWide, stubApi } from "../test-utils";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-18T06:30:00Z"));
});
afterEach(() => vi.useRealTimers());

function setup(lists = twoLists) {
  const fake = fakeWatchlists(lists, [relianceQuote, tcsQuote, abbQuote], [abbHit]);
  const fetchMock = stubApi({ "GET /api/market/session": openSession, ...fake.routes });
  renderAt("/");
  return { fake, fetchMock };
}

/** The rows of the list on screen, by their link to the stock page. */
async function rowLinks(): Promise<string[]> {
  const list = await screen.findByRole("list", { name: "Stocks in this watchlist" });
  return within(list)
    .getAllByRole("link")
    .map((a) => a.getAttribute("href") ?? "");
}

describe("Watchlist panel", () => {
  it("lists stocks with price, change and as-of", async () => {
    setup();
    expect(await screen.findByRole("heading", { name: "Watchlist", level: 1 })).toBeInTheDocument();
    expect(await screen.findByRole("combobox", { name: "Watchlist" })).toHaveDisplayValue(
      "My watchlist",
    );
    expect(await rowLinks()).toEqual(["/stocks/RELIANCE", "/stocks/TCS"]);
    const reliance = screen.getByRole("link", { name: /RELIANCE/ });
    expect(reliance).toHaveTextContent("Reliance Industries Ltd.");
    expect(await within(reliance).findByText("₹1,284.50")).toBeInTheDocument();
    expect(within(reliance).getByText("▲ +₹15.20 (+1.2%)")).toBeInTheDocument();
    const tcs = screen.getByRole("link", { name: /TCS/ });
    expect(within(tcs).getByText("▼ −₹34.00 (−1.0%)")).toBeInTheDocument();
    expect(screen.getByText("Delayed · as of 11:42 am")).toBeInTheDocument();
  });

  it("searches and adds a stock", async () => {
    const { fetchMock } = setup(oneList);
    await userEvent.type(
      await screen.findByRole("searchbox", { name: "Search stocks to add" }),
      "abb",
    );
    const add = await screen.findByRole("button", { name: "Add ABB to My watchlist" });
    expect(screen.getByRole("link", { name: /ABB India Ltd\./ })).toHaveAttribute(
      "href",
      "/stocks/ABB",
    );
    await userEvent.click(add);
    expect(await rowLinks()).toEqual(["/stocks/ABB"]);
    expect(await screen.findByRole("button", { name: "Added ✓" })).toBeDisabled();
    const post = fetchMock.mock.calls.find(
      (c) => String(c[0]) === "/api/watchlists/1/items" && c[1]?.method === "POST",
    );
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ symbol: "ABB" });
  });

  it("removes a stock in edit mode", async () => {
    setup();
    await rowLinks();
    await userEvent.click(screen.getByRole("button", { name: "Edit" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove RELIANCE" }));
    await waitFor(async () => expect(await rowLinks()).toEqual(["/stocks/TCS"]));
  });

  it("creates a list and switches to it", async () => {
    setup(oneList);
    expect(await screen.findByRole("heading", { name: "My watchlist" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "New list" }));
    await userEvent.type(screen.getByRole("textbox", { name: "List name" }), "Banks");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("combobox", { name: "Watchlist" })).toHaveDisplayValue("Banks");
    expect(
      screen.getByText(
        "Your watchlist is empty. Search above to add stocks, or add them from Strategies.",
      ),
    ).toBeInTheDocument();
  });

  it("falls back to the first list when the shown one is deleted", async () => {
    setup();
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Watchlist" }),
      "Banks",
    );
    await userEvent.click(screen.getByRole("button", { name: "Edit" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete list" }));
    expect(screen.getByText("Delete Banks?")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByRole("heading", { name: "My watchlist" })).toBeInTheDocument();
    expect(await rowLinks()).toEqual(["/stocks/RELIANCE", "/stocks/TCS"]);
  });

  it("renames a list", async () => {
    setup(oneList);
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    await userEvent.click(screen.getByRole("button", { name: "Rename list" }));
    const name = screen.getByRole("textbox", { name: "List name" });
    await userEvent.clear(name);
    await userEvent.type(name, "Long term");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("heading", { name: "Long term" })).toBeInTheDocument();
  });

  it("asks before deleting a list with stocks", async () => {
    setup(twoLists);
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete list" }));
    expect(screen.getByText("Delete My watchlist? This removes its 2 stocks.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Keep" }));
    expect(await rowLinks()).toEqual(["/stocks/RELIANCE", "/stocks/TCS"]);
  });

  it("shows the full-list message", async () => {
    const { fake } = setup(oneList);
    fake.state.full = true;
    await userEvent.type(
      await screen.findByRole("searchbox", { name: "Search stocks to add" }),
      "abb",
    );
    await userEvent.click(await screen.findByRole("button", { name: "Add ABB to My watchlist" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(FULL_LIST);
  });

  it("shows the empty state", async () => {
    setup(oneList);
    expect(
      await screen.findByText(
        "Your watchlist is empty. Search above to add stocks, or add them from Strategies.",
      ),
    ).toBeInTheDocument();
  });
});

describe("Watchlist panel on a computer", () => {
  it("has Buy and Sell links on each row", async () => {
    setWide(true);
    const fake = fakeWatchlists(twoLists, [relianceQuote, tcsQuote, abbQuote], [abbHit]);
    stubApi({ "GET /api/market/session": openSession, "GET /api/orders": [], ...fake.routes });
    renderAt("/orders");
    const list = await screen.findByRole("list", { name: "Stocks in this watchlist" });
    const buy = within(list).getByRole("link", { name: "Buy RELIANCE" });
    const sell = within(list).getByRole("link", { name: "Sell RELIANCE" });
    expect(buy).toHaveAttribute("href", "/stocks/RELIANCE?trade=buy");
    expect(sell).toHaveAttribute("href", "/stocks/RELIANCE?trade=sell");
  });
});
