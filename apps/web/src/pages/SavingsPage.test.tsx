import type { EntriesPage } from "@algo-trader/api-client";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { oneList, openSession } from "../marketFixtures";
import { Status, renderAt, stubApi } from "../test-utils";
import { funded } from "../tradingFixtures";

const entry = (id: number, words: string, amount: number, after: number) => ({
  id,
  at: "2026-12-18T05:30:00Z",
  kind: "added",
  words,
  amount_paise: amount,
  balance_paise: after,
  order_id: null,
});

const page1: EntriesPage = {
  entries: [
    entry(3, "Bought 10 RELIANCE", -1284500, 48715500),
    entry(2, "Added", 50000000, 50000000),
  ],
  next_before_id: 2,
};
const page2: EntriesPage = { entries: [entry(1, "Added", 1000000, 1000000)], next_before_id: null };

function routes(extra: Record<string, unknown> = {}) {
  return {
    "GET /api/market/session": openSession,
    "GET /api/watchlists": oneList,
    "GET /api/savings": { ...funded, blocked_paise: 1200000, available_paise: 48800000 },
    "GET /api/savings/entries": (_b: unknown, { url }: { url: URL }) =>
      url.searchParams.get("before_id") ? page2 : page1,
    ...extra,
  };
}

describe("Savings page", () => {
  it("shows balance, blocked money and what's available", async () => {
    stubApi(routes());
    renderAt("/savings");
    expect(await screen.findByRole("heading", { name: "Savings", level: 1 })).toBeInTheDocument();
    const tile = (label: string) => screen.getByText(label).parentElement;
    await waitFor(() => expect(tile("Balance")).toHaveTextContent("₹5,00,000.00"));
    expect(tile("Blocked for waiting orders")).toHaveTextContent("₹12,000.00");
    expect(tile("Available")).toHaveTextContent("₹4,88,000.00");
  });

  it("adds money with the quick buttons", async () => {
    const fetchMock = stubApi(routes({ "POST /api/savings/add": funded }));
    renderAt("/savings");
    const sent: number[] = [];
    for (const [name, paise] of [
      ["Add ₹10,000", 1_000_000],
      ["Add ₹1,00,000", 10_000_000],
      ["Add ₹10,00,000", 100_000_000],
    ] as const) {
      await userEvent.click(await screen.findByRole("button", { name }));
      await waitFor(() => {
        const posts = fetchMock.mock.calls.filter(([, i]) => i?.method === "POST");
        expect(posts).toHaveLength(sent.length + 1);
      });
      sent.push(paise);
    }
    const bodies = fetchMock.mock.calls
      .filter(([, i]) => i?.method === "POST")
      .map(([, i]) => JSON.parse(String(i?.body)) as { amount_paise: number });
    expect(bodies.map((b) => b.amount_paise)).toEqual(sent);
  });

  it("adds and takes out any amount, and shows errors", async () => {
    const fetchMock = stubApi(
      routes({
        "POST /api/savings/add": funded,
        "POST /api/savings/take-out": new Status(422, {
          detail: "You can take out up to ₹4,88,000.00, your available money.",
        }),
      }),
    );
    renderAt("/savings");
    const amount = await screen.findByLabelText("Amount");
    await userEvent.type(amount, "1,280.5");
    await userEvent.click(screen.getByRole("button", { name: "Add money" }));
    await waitFor(() => {
      const post = fetchMock.mock.calls.find(([u]) => String(u) === "/api/savings/add");
      expect(JSON.parse(String(post?.[1]?.body))).toEqual({ amount_paise: 128050 });
    });

    await userEvent.type(screen.getByLabelText("Amount to take out"), "9,99,999");
    await userEvent.click(screen.getByRole("button", { name: "Take out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "You can take out up to ₹4,88,000.00, your available money.",
    );

    await userEvent.clear(amount);
    await userEvent.type(amount, "12.345");
    await userEvent.click(screen.getByRole("button", { name: "Add money" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter an amount like 1,280.50.");
  });

  it("lists the history and shows older entries", async () => {
    stubApi(routes());
    renderAt("/savings");
    const table = await screen.findByRole("table", { name: "History" });
    const heads = within(table).getAllByRole("columnheader");
    expect(heads.map((h) => h.textContent)).toEqual([
      "Date and time",
      "What happened",
      "Amount",
      "Balance after",
    ]);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("18 Dec 2026, 11:00 am");
    expect(rows[0]).toHaveTextContent("Bought 10 RELIANCE");
    expect(rows[0]).toHaveTextContent("−₹12,845.00");
    expect(rows[0]).toHaveTextContent("₹4,87,155.00");
    await userEvent.click(screen.getByRole("button", { name: "Show older" }));
    await waitFor(() => expect(within(table).getAllByRole("row")).toHaveLength(4));
    expect(screen.queryByRole("button", { name: "Show older" })).not.toBeInTheDocument();
  });

  it("says so when there is no history", async () => {
    stubApi(routes({ "GET /api/savings/entries": { entries: [], next_before_id: null } }));
    renderAt("/savings");
    expect(
      await screen.findByText("Nothing here yet. Add practice money to start."),
    ).toBeInTheDocument();
  });
});
