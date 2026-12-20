import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { pullbackStrategy, qualityStrategy, today } from "./fixtures";
import { oneList, openSession, staleSession } from "./marketFixtures";
import { fakeWatchlists, renderAt, setWide, stubApi } from "./test-utils";

function stubAll(session = openSession) {
  return stubApi({
    "GET /api/market/session": session,
    "GET /api/screens/today": today,
    "GET /api/strategies": [pullbackStrategy, qualityStrategy],
    ...fakeWatchlists(oneList).routes,
  });
}

const FOOTER = "Experiment, not investment advice. Prices from Yahoo Finance, delayed.";

describe("layout", () => {
  it("phone: Watchlist and Strategies tabs, header and footer", async () => {
    stubAll();
    renderAt("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((l) => l.textContent)).toEqual(["Watchlist", "Strategies"]);
    expect(within(nav).getByRole("link", { name: "Watchlist" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Algo Trader" })).toHaveAttribute("href", "/");
    expect(screen.getByText("Practice money")).toBeInTheDocument();
    const banner = screen
      .getByRole("link", { name: "Algo Trader" })
      .closest("header") as HTMLElement;
    expect(await within(banner).findByText("24,612.30")).toBeInTheDocument();
    expect(within(banner).getByText("NIFTY 50")).toBeInTheDocument();
    expect(within(banner).getByText("Open")).toBeInTheDocument();
    expect(screen.getByText(new RegExp(FOOTER.replaceAll(".", "\\.")))).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "System health" })).toHaveAttribute("href", "/health");
  });

  it("phone: More opens Day trader, Plugins and System health", async () => {
    stubAll();
    renderAt("/");
    const more = await screen.findByRole("button", { name: "More" });
    expect(more).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(more);
    expect(more).toHaveAttribute("aria-expanded", "true");
    const menu = screen.getByRole("list", { name: "More pages" });
    expect(
      within(menu)
        .getAllByRole("link")
        .map((l) => [l.textContent, l.getAttribute("href")]),
    ).toEqual([
      ["Day trader", "/daytrader"],
      ["Plugins", "/plugins"],
      ["System health", "/health"],
    ]);
  });

  it("computer: watchlist beside the page, Strategies and More on top", async () => {
    setWide(true);
    stubAll();
    renderAt("/");
    const aside = await screen.findByRole("complementary", { name: "Watchlist" });
    expect(await within(aside).findByRole("heading", { name: "My watchlist" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(
      within(nav)
        .getAllByRole("link")
        .map((l) => l.textContent),
    ).toEqual(["Strategies"]);
    expect(within(nav).getByRole("button", { name: "More" })).toBeInTheDocument();
    // The home page on a computer is today's picks, beside the watchlist.
    expect(await screen.findByRole("heading", { name: "Today", level: 1 })).toBeInTheDocument();
  });

  it("shows the stale banner", async () => {
    stubAll(staleSession);
    renderAt("/");
    expect(
      await screen.findByText("Prices aren't updating. Last update 11:42 am."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Prices aren't updating. Last update 11:42 am.").closest("[role=status]"),
    ).not.toBeNull();
  });

  it("marks Strategies current on a strategy page", async () => {
    stubAll();
    renderAt("/strategies");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Strategies" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("link", { name: "Watchlist" })).not.toHaveAttribute(
      "aria-current",
    );
  });
});
