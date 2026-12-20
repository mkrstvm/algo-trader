import type { OrderOut } from "@algo-trader/api-client";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { oneList, openSession } from "../marketFixtures";
import { Status, renderAt, stubApi } from "../test-utils";
import { doneOrder, waitingOrder } from "../tradingFixtures";

const cancelled: OrderOut = {
  ...waitingOrder,
  order_id: 10,
  status: "CANCELLED",
  status_message: "Cancelled at market close",
  blocked_paise: 0,
};
const stop: OrderOut = {
  ...waitingOrder,
  order_id: 13,
  transaction_type: "SELL",
  order_type: "SL-M",
  price_paise: null,
  trigger_price_paise: 125_000,
  status: "TRIGGER PENDING",
  blocked_paise: 0,
};

const base = { "GET /api/market/session": openSession, "GET /api/watchlists": oneList };

describe("Orders page", () => {
  it("lists waiting orders, then done and cancelled, with status words", async () => {
    stubApi({ ...base, "GET /api/orders": [stop, waitingOrder, doneOrder, cancelled] });
    renderAt("/orders");
    const waiting = await screen.findByRole("list", { name: "Waiting orders" });
    const rows = within(waiting).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Waiting for trigger");
    expect(rows[0]).toHaveTextContent("if the price falls to ₹1,250.00");
    expect(rows[1]).toHaveTextContent("Buy 10 RELIANCE at ₹1,200.00");
    expect(rows[1]).toHaveTextContent("Waiting");
    expect(rows[1]).toHaveTextContent("₹12,000.00 blocked");
    expect(within(waiting).getAllByRole("button", { name: "Cancel RELIANCE" })).toHaveLength(2);

    const done = screen.getByRole("list", { name: "Done and cancelled orders" });
    const rest = within(done).getAllByRole("listitem");
    expect(rest[0]).toHaveTextContent("Done");
    expect(rest[0]).toHaveTextContent("at ₹1,284.50");
    expect(rest[1]).toHaveTextContent("Cancelled: Cancelled at market close");
    expect(within(done).queryByRole("button", { name: /Cancel/ })).toBeNull();
  });

  it("cancels a waiting order", async () => {
    let orders = [waitingOrder];
    const fetchMock = stubApi({
      ...base,
      "GET /api/orders": () => orders,
      "POST /api/orders/:id/cancel": () => {
        orders = [{ ...waitingOrder, status: "CANCELLED", blocked_paise: 0 }];
        return orders[0];
      },
    });
    renderAt("/orders");
    await userEvent.click(await screen.findByRole("button", { name: "Cancel RELIANCE" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.map(([u]) => String(u))).toContain("/api/orders/12/cancel"),
    );
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Cancel RELIANCE" })).toBeNull(),
    );
    expect(await screen.findByText("No orders are waiting.")).toBeInTheDocument();
  });

  it("shows why a cancel was refused", async () => {
    stubApi({
      ...base,
      "GET /api/orders": [waitingOrder],
      "POST /api/orders/:id/cancel": new Status(409, {
        detail: "This order is no longer waiting.",
      }),
    });
    renderAt("/orders");
    await userEvent.click(await screen.findByRole("button", { name: "Cancel RELIANCE" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This order is no longer waiting.");
  });

  it("says so with no orders, and explains the limits", async () => {
    stubApi({ ...base, "GET /api/orders": [] });
    renderAt("/orders");
    expect(await screen.findByText("No orders yet. Buy from a stock’s page.")).toBeInTheDocument();
    const help = screen.getByText("How practice trading works");
    await userEvent.click(help);
    expect(screen.getByText(/free and delayed, a minute or more behind/)).toBeVisible();
    expect(
      screen.getByText(/Splits, bonuses and dividends don't change your holdings/),
    ).toBeVisible();
    expect(screen.getByText(/no slippage and no partial fills/)).toBeVisible();
  });
});
