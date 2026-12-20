import type { OrderIn, OrderOut, OrderPreview } from "@algo-trader/api-client";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { oneList, openSession, relianceDays, relianceStock } from "../marketFixtures";
import { Status, renderAt, stubApi } from "../test-utils";
import { doneOrder, reliancePosition, waitingOrder } from "../tradingFixtures";

const preview: OrderPreview = {
  price_paise: 128_450,
  value_paise: 1_284_500,
  charges_paise: 1_525,
  total_paise: 1_286_025,
  available_paise: 50_000_000,
  free_shares: 0,
  note: "Fills now at about ₹1,284.50.",
  errors: [],
};

function routes(extra: Record<string, unknown> = {}, held = reliancePosition) {
  return {
    "GET /api/market/session": openSession,
    "GET /api/stocks/RELIANCE": relianceStock(),
    "GET /api/stocks/RELIANCE/days": relianceDays,
    "GET /api/watchlists": oneList,
    "GET /api/portfolio/stocks/RELIANCE": held,
    "GET /api/trading/settings": { squareoff_at: "15:20" },
    "POST /api/orders/preview": preview,
    "POST /api/orders": new Status(201, doneOrder),
    ...extra,
  };
}

function bodies(fetchMock: ReturnType<typeof stubApi>, url: string): OrderIn[] {
  return fetchMock.mock.calls
    .filter(([u, i]) => String(u) === url && i?.method === "POST")
    .map(([, i]) => JSON.parse(String(i?.body)) as OrderIn);
}

describe("Order ticket", () => {
  it("opens from ?trade=buy with product and order-type choices", async () => {
    stubApi(routes());
    renderAt("/stocks/RELIANCE?trade=buy");
    const ticket = await screen.findByRole("form", { name: "Buy RELIANCE" });
    const product = within(ticket).getByRole("radiogroup", { name: "Product" });
    expect(within(product).getByRole("radio", { name: "Delivery" })).toBeChecked();
    expect(within(ticket).getByText("Keep the shares as long as you like.")).toBeInTheDocument();
    await userEvent.click(within(product).getByRole("radio", { name: "Intraday" }));
    expect(
      await within(ticket).findByText("The app sells them at 3:20 pm today."),
    ).toBeInTheDocument();
    const kinds = within(ticket).getByRole("radiogroup", { name: "Order type" });
    expect(
      within(kinds)
        .getAllByRole("radio")
        .map((r) => r.getAttribute("value")),
    ).toEqual(["MARKET", "LIMIT"]); // Stop-loss only when selling
    expect(within(ticket).getByRole("button", { name: "Buy 1 share" })).toBeInTheDocument();
  });

  it("shows the preview 300 ms after typing stops, and places the order", async () => {
    const fetchMock = stubApi(routes());
    renderAt("/stocks/RELIANCE?trade=buy");
    const ticket = await screen.findByRole("form", { name: "Buy RELIANCE" });
    const shares = within(ticket).getByLabelText("Shares");
    await userEvent.clear(shares);
    await userEvent.type(shares, "10");
    expect(
      await within(ticket).findByText("Cost ≈ ₹12,845.00 · Charges ≈ ₹15.25"),
    ).toBeInTheDocument();
    expect(within(ticket).getByText("Available in Savings ₹5,00,000.00")).toBeInTheDocument();
    expect(within(ticket).getByText("Fills now at about ₹1,284.50.")).toBeInTheDocument();
    // One preview for the settled inputs, not one per key.
    await waitFor(() =>
      expect(bodies(fetchMock, "/api/orders/preview").at(-1)).toMatchObject({
        quantity: 10,
        order_type: "MARKET",
        product: "CNC",
      }),
    );
    const asked = bodies(fetchMock, "/api/orders/preview");
    expect(asked.every((b) => b.quantity === 1 || b.quantity === 10)).toBe(true);

    await userEvent.click(within(ticket).getByRole("button", { name: "Buy 10 shares" }));
    expect(await within(ticket).findByRole("status")).toHaveTextContent(
      "Done: bought 10 RELIANCE at ₹1,284.50.",
    );
    expect(within(ticket).getByRole("link", { name: "See Orders" })).toHaveAttribute(
      "href",
      "/orders",
    );
    expect(bodies(fetchMock, "/api/orders")).toEqual([
      expect.objectContaining({
        tradingsymbol: "RELIANCE",
        transaction_type: "BUY",
        quantity: 10,
        product: "CNC",
        order_type: "MARKET",
      }),
    ]);
  });

  it("asks for a limit price and says when the order waits", async () => {
    const waiting: OrderOut = waitingOrder;
    const fetchMock = stubApi(routes({ "POST /api/orders": new Status(201, waiting) }));
    renderAt("/stocks/RELIANCE?trade=buy");
    const ticket = await screen.findByRole("form", { name: "Buy RELIANCE" });
    await userEvent.click(within(ticket).getByRole("radio", { name: "Limit" }));
    await userEvent.type(within(ticket).getByLabelText("Limit price"), "1,200");
    const shares = within(ticket).getByLabelText("Shares");
    await userEvent.clear(shares);
    await userEvent.type(shares, "10");
    const submit = within(ticket).getByRole("button", { name: "Buy 10 shares" });
    await waitFor(() => expect(submit).toBeEnabled());
    await userEvent.click(submit);
    expect(await within(ticket).findByRole("status")).toHaveTextContent(
      "Waiting: buy 10 RELIANCE at ₹1,200.00.",
    );
    expect(bodies(fetchMock, "/api/orders")[0]).toMatchObject({
      order_type: "LIMIT",
      price_paise: 120_000,
    });
  });

  it("shows the first problem in words and won't place", async () => {
    stubApi(
      routes({
        "POST /api/orders/preview": {
          ...preview,
          note: "",
          errors: [
            "Not enough money: this needs about ₹12,860.25 and you have ₹100.00 available. Add money in Savings.",
          ],
        },
      }),
    );
    renderAt("/stocks/RELIANCE?trade=buy");
    const ticket = await screen.findByRole("form", { name: "Buy RELIANCE" });
    expect(await within(ticket).findByRole("alert")).toHaveTextContent("Not enough money");
    expect(within(ticket).getByRole("button", { name: "Buy 1 share" })).toBeDisabled();
  });

  it("shows a refusal from placing in role=alert", async () => {
    stubApi(
      routes({
        "POST /api/orders": new Status(422, {
          detail: "There's no price for RELIANCE yet. Try again in a minute.",
        }),
      }),
    );
    renderAt("/stocks/RELIANCE?trade=buy");
    const ticket = await screen.findByRole("form", { name: "Buy RELIANCE" });
    const submit = within(ticket).getByRole("button", { name: "Buy 1 share" });
    await waitFor(() => expect(submit).toBeEnabled());
    await userEvent.click(submit);
    expect(await within(ticket).findByRole("alert")).toHaveTextContent("There's no price");
  });

  it("sell offers Stop-loss and reads Sell N shares", async () => {
    stubApi(routes());
    renderAt("/stocks/RELIANCE?trade=sell");
    const ticket = await screen.findByRole("form", { name: "Sell RELIANCE" });
    const kinds = within(ticket).getByRole("radiogroup", { name: "Order type" });
    expect(within(kinds).getByRole("radio", { name: "Stop-loss" })).toBeInTheDocument();
    await userEvent.click(within(kinds).getByRole("radio", { name: "Stop-loss" }));
    expect(within(ticket).getByLabelText("Trigger price")).toBeInTheDocument();
    expect(within(ticket).getByRole("button", { name: "Sell 1 share" })).toBeInTheDocument();
  });
});

describe("Stock page Buy and Sell", () => {
  it("always shows Buy, and Sell only when you hold shares", async () => {
    stubApi(routes());
    renderAt("/stocks/RELIANCE");
    expect(await screen.findByRole("button", { name: "Buy" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Sell" })).toBeInTheDocument();
  });

  it("hides Sell with no shares", async () => {
    stubApi(routes({}, { ...reliancePosition, shares: 0, avg_paise: null, days: [] }));
    renderAt("/stocks/RELIANCE");
    await screen.findByRole("button", { name: "Buy" });
    await waitFor(() => expect(screen.queryByRole("button", { name: "Sell" })).toBeNull());
  });

  it("Buy opens the ticket", async () => {
    stubApi(routes());
    renderAt("/stocks/RELIANCE");
    await userEvent.click(await screen.findByRole("button", { name: "Buy" }));
    expect(await screen.findByRole("form", { name: "Buy RELIANCE" })).toBeInTheDocument();
  });
});

describe("Stock page: your shares", () => {
  it("shows what you hold and adds your columns to day by day", async () => {
    stubApi(routes());
    renderAt("/stocks/RELIANCE");
    expect(
      await screen.findByText(
        "Your shares: 10 · avg ₹1,250.00 · P&L +₹345.00 (+2.76%) · today +₹152.00",
      ),
    ).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Day by day" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual(["Date", "Close", "Change", "Change %", "Your shares", "Your P&L"]);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("+₹152.00");
    expect(rows[1]).toHaveTextContent("−₹109.00");
  });

  it("shows nothing extra when you never held it", async () => {
    stubApi(routes({}, { ...reliancePosition, shares: 0, avg_paise: null, days: [] }));
    renderAt("/stocks/RELIANCE");
    const table = await screen.findByRole("table", { name: "Day by day" });
    expect(within(table).queryByText("Your shares")).toBeNull();
    expect(screen.queryByText(/^Your shares:/)).toBeNull();
  });
});
