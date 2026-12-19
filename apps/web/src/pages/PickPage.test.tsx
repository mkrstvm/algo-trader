import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { barsFor, pullbackRun, qualityRun } from "../fixtures";
import { oneList } from "../marketFixtures";
import { renderAt, stubApi } from "../test-utils";

describe("Pick detail", () => {
  it("shows reasons, metrics and chart summary", async () => {
    stubApi({
      "GET /api/screens/runs/11": pullbackRun,
      "GET /api/market/bars/ALPHA.NS": barsFor("ALPHA.NS", "Alpha Industries"),
      "GET /api/watchlists": oneList,
    });
    renderAt("/runs/11/ALPHA.NS");

    expect(
      await screen.findByRole("heading", { name: "Alpha Industries", level: 1 }),
    ).toBeInTheDocument();
    expect(screen.getByText(/ALPHA\.NS/)).toBeInTheDocument();
    expect(screen.getByLabelText("Score 82 out of 100")).toBeInTheDocument();

    const why = screen.getByRole("region", { name: "Why it was picked" });
    expect(within(why).getAllByRole("listitem")).toHaveLength(4);
    expect(within(why).getByText("RSI 41: a recent dip")).toBeInTheDocument();

    const metrics = screen.getByRole("table", { name: "Metrics" });
    expect(within(metrics).getByRole("row", { name: "RSI 41.2" })).toBeInTheDocument();
    expect(within(metrics).getByRole("row", { name: "Dip from high 6.3%" })).toBeInTheDocument();
    expect(within(metrics).getByRole("row", { name: "Close ₹1,241" })).toBeInTheDocument();

    const summary = await screen.findByText(/Adjusted close went from/);
    expect(summary).toHaveTextContent(
      "Adjusted close went from ₹1,000 on 1 Oct 2025 to ₹1,299 on 27 Jul 2026, up 29.9%. " +
        "It ended 1.9% above its 50-day average and 8.3% above its 200-day average.",
    );
    expect(screen.getByRole("img", { name: /Adjusted close went from/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Today" })).toHaveAttribute("href", "/picks");
    expect(screen.getByRole("link", { name: "Live price and day by day" })).toHaveAttribute(
      "href",
      "/stocks/ALPHA",
    );
    expect(
      await screen.findByRole("button", { name: "Add to watchlist (ALPHA)" }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/temporary dip from a broken business/)).not.toBeInTheDocument();
  });

  it("a Quality pick carries the research notice", async () => {
    const run = { ...qualityRun, picks: pullbackRun.picks };
    stubApi({
      "GET /api/screens/runs/12": run,
      "GET /api/market/bars/ALPHA.NS": barsFor("ALPHA.NS", "Alpha Industries"),
    });
    renderAt("/runs/12/ALPHA.NS");
    expect(await screen.findByText(/temporary dip from a broken business/)).toBeInTheDocument();
  });

  it("a symbol not in the run says so", async () => {
    stubApi({ "GET /api/screens/runs/11": pullbackRun });
    renderAt("/runs/11/GAMMA.NS");
    expect(await screen.findByText("GAMMA.NS isn't one of this run's picks.")).toBeInTheDocument();
  });
});
