import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderAt, stubApi } from "../test-utils";

describe("Plugins", () => {
  it("lists installed plugins and the brokers still to come", async () => {
    stubApi({
      "GET /api/plugins": {
        data_sources: [{ id: "yahoo", name: "Yahoo Finance" }],
        strategies: [
          { id: "pullback_uptrend", name: "Pullback in an uptrend" },
          { id: "quality_discount", name: "Quality at a discount" },
        ],
        brokers: [],
      },
    });
    renderAt("/plugins");

    const data = await screen.findByRole("region", { name: "Data sources" });
    expect(within(data).getByText("Yahoo Finance")).toBeInTheDocument();
    const strategies = screen.getByRole("region", { name: "Strategies" });
    expect(within(strategies).getAllByRole("listitem")).toHaveLength(2);

    const brokers = screen.getByRole("region", { name: "Brokers" });
    const rows = within(brokers).getAllByRole("listitem");
    expect(rows.map((r) => r.textContent)).toEqual([
      "Paper tradingPhase 1, not available yet",
      "Zerodha KitePhase 2, not available yet",
    ]);
  });
});
