import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { idleStatus, today } from "../fixtures";
import { oneList } from "../marketFixtures";
import { Status, renderAt, stubApi } from "../test-utils";

const NO_DATA = new Status(409, { detail: "No market data yet. Run a refresh first." });

afterEach(() => {
  vi.useRealTimers();
});

describe("Today", () => {
  it("renders both lists with reasons and notes", async () => {
    stubApi({ "GET /api/screens/today": today });
    renderAt("/picks");

    expect(await screen.findByRole("heading", { name: "Today", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText("As of 11 Dec 2026")).toBeInTheDocument();

    const pullback = screen.getByRole("region", { name: "Pullback in an uptrend" });
    const cards = within(pullback).getAllByRole("listitem");
    expect(cards).toHaveLength(2);
    const first0 = cards[0] as HTMLElement;
    const first = within(first0).getByRole("link");
    expect(first).toHaveAttribute("href", "/runs/11/ALPHA.NS");
    expect(first).toHaveTextContent("Alpha Industries");
    expect(first).toHaveTextContent("ALPHA.NS");
    expect(first).toHaveTextContent("₹1,241");
    // The first two reasons only.
    expect(first).toHaveTextContent("Uptrend: 8% above its 200-day average");
    expect(first).toHaveTextContent("Dipped 6.3% from its 20-day high");
    expect(first).not.toHaveTextContent("RSI 41");
    expect(within(first0).getByLabelText("Score 82 out of 100")).toBeInTheDocument();
    expect(within(pullback).getByText("Only 2 stocks passed the filters.")).toBeInTheDocument();
    expect(within(pullback).getByText("Short term")).toBeInTheDocument();

    const quality = screen.getByRole("region", { name: "Quality at a discount" });
    expect(within(quality).getByText("No stocks passed the filters.")).toBeInTheDocument();
    expect(within(quality).getByText(/temporary dip from a broken business/)).toBeInTheDocument();
    expect(within(quality).getByText("Long term")).toBeInTheDocument();
  });

  it("with no data shows the refresh prompt", async () => {
    stubApi({ "GET /api/screens/today": NO_DATA });
    renderAt("/picks");

    expect(await screen.findByText("No market data yet")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh prices" })).toBeEnabled();
  });

  it("refresh button polls until done", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let running = true;
    let hasData = false;
    const fetchMock = stubApi({
      "GET /api/screens/today": () => (hasData ? today : NO_DATA),
      "POST /api/market/refresh": new Status(202, { status: "started" }),
      "GET /api/market/status": () => ({ ...idleStatus, running }),
    });
    renderAt("/picks");
    await screen.findByText("No market data yet");

    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    await user.click(screen.getByRole("button", { name: "Refresh prices" }));

    expect(await screen.findByRole("button", { name: "Refreshing…" })).toBeDisabled();
    const statusCalls = () =>
      fetchMock.mock.calls.filter(([u]) => String(u).includes("/api/market/status")).length;
    await vi.waitFor(() => expect(statusCalls()).toBe(1));

    // Still running: polls again after 2 s.
    await act(() => vi.advanceTimersByTimeAsync(2000));
    await vi.waitFor(() => expect(statusCalls()).toBe(2));
    expect(screen.getByRole("button", { name: "Refreshing…" })).toBeDisabled();

    // Done: stops polling and loads the new lists.
    running = false;
    hasData = true;
    await act(() => vi.advanceTimersByTimeAsync(2000));
    expect(await screen.findByRole("region", { name: "Pullback in an uptrend" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Refresh prices" })).toBeEnabled();
    expect(screen.getByText("Prices updated.")).toBeInTheDocument();
    const calls = statusCalls();
    await act(() => vi.advanceTimersByTimeAsync(6000));
    expect(statusCalls()).toBe(calls);
  });

  it("shows a failed refresh", async () => {
    stubApi({
      "GET /api/screens/today": today,
      "POST /api/market/refresh": new Status(202, { status: "started" }),
      "GET /api/market/status": {
        ...idleStatus,
        last: {
          started_at: "2026-12-11T11:00:00Z",
          finished_at: "2026-12-11T11:01:00Z",
          error: "Yahoo returned no data",
          result: null,
        },
      },
    });
    renderAt("/picks");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Refresh prices" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The refresh failed: Yahoo returned no data",
    );
  });

  it("adds a pick to the watchlist", async () => {
    stubApi({ "GET /api/screens/today": today, "GET /api/watchlists": oneList });
    renderAt("/picks");
    const pullback = await screen.findByRole("region", { name: "Pullback in an uptrend" });
    const first = within(pullback).getAllByRole("listitem")[0] as HTMLElement;
    expect(
      await within(first).findByRole("button", { name: "Add to watchlist (ALPHA)" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All strategies" })).toHaveAttribute(
      "href",
      "/strategies",
    );
  });
});
