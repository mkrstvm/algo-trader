import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { emptyState, limits, stateWith } from "../daytraderFixtures";
import { renderAt, stubApi } from "../test-utils";

describe("Paper account", () => {
  it("says there are no trades in a fresh workspace", async () => {
    stubApi({
      "GET /api/daytrader/state": emptyState,
      "GET /api/daytrader/config": limits,
    });
    renderAt("/daytrader/account");
    expect(await screen.findByText("No paper trades yet.")).toBeInTheDocument();
  });

  it("shows cash, a position and today's trade", async () => {
    stubApi({
      "GET /api/daytrader/state": stateWith({
        portfolio: {
          currency: "INR",
          cash: 13166,
          positions: [
            {
              ticker: "RELIANCE",
              product: "MIS",
              shares: 30,
              lots: [{ id: "RELIANCE-1", date: "2026-12-17", shares: 30, cost: 36834 }],
            },
          ],
        },
        broker: {
          orders: [
            {
              at: "2026-12-17 09:50",
              symbol: "RELIANCE",
              side: "BUY",
              qty: 30,
              status: "placed",
              paper_fill: true,
            },
          ],
        },
      }),
      "GET /api/daytrader/config": limits,
    });
    renderAt("/daytrader/account");
    expect(await screen.findByText("₹13,166")).toBeInTheDocument();
    const positions = screen.getByRole("table", { name: "Positions" });
    const [, row] = within(positions).getAllByRole("row");
    if (!row) throw new Error("no position row");
    expect(row).toHaveTextContent("RELIANCE");
    expect(row).toHaveTextContent("30");
    expect(row).toHaveTextContent("₹36,834");
    const trades = screen.getByRole("table", { name: "Trade log" });
    expect(within(trades).getAllByRole("row")[1]).toHaveTextContent("BUY");
  });

  it("saves the limits with PUT", async () => {
    let saved: unknown;
    stubApi({
      "GET /api/daytrader/state": emptyState,
      "GET /api/daytrader/config": limits,
      "PUT /api/daytrader/config": (body: unknown) => {
        saved = body;
        return body;
      },
    });
    renderAt("/daytrader/account");
    const user = userEvent.setup();
    const budget = await screen.findByLabelText("Paper money (₹)");
    await user.clear(budget);
    await user.type(budget, "75000");
    await user.click(screen.getByRole("button", { name: "Save limits" }));
    expect(saved).toEqual({ ...limits, budget: 75000 });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
  });
});
