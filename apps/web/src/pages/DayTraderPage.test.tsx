import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { daytraderSkills, emptyState } from "../daytraderFixtures";
import { renderAt, stubApi } from "../test-utils";

describe("Day trader", () => {
  it("shows paper only, the notes, the flow and eleven cards", async () => {
    stubApi({
      "GET /api/daytrader/skills": daytraderSkills,
      "GET /api/daytrader/state": emptyState,
    });
    renderAt("/daytrader");

    expect(await screen.findByRole("heading", { name: "Day trader" })).toBeInTheDocument();
    expect(screen.getByText("Paper only")).toBeInTheDocument();
    expect(screen.getByText(/Nothing here can place a real order/)).toBeInTheDocument();
    expect(screen.getByText(/Zerodha does not allow intraday \(MIS\) trades/)).toBeInTheDocument();

    const flow = await screen.findByRole("list", { name: "One trade, step by step" });
    expect(within(flow).getAllByRole("link")).toHaveLength(9);
    expect(within(flow).getByRole("link", { name: /1\. Scanner/ })).toHaveAttribute(
      "href",
      "/daytrader/scanner",
    );

    const cards = screen.getByRole("list", { name: "Skills" });
    const items = within(cards).getAllByRole("listitem");
    expect(items).toHaveLength(11);
    const [first] = items;
    if (!first) throw new Error("no cards");
    expect(within(first).getByText(/Finds stocks worth watching/)).toBeInTheDocument();
    expect(within(first).getByText("Not run yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Paper account" })).toHaveAttribute(
      "href",
      "/daytrader/account",
    );
  });
});
