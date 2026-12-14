import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { backtestDone, listItem, pullbackStrategy, qualityStrategy } from "../fixtures";
import { Status, renderAt, stubApi } from "../test-utils";

const STRATEGIES = { "GET /api/strategies": [pullbackStrategy, qualityStrategy] };
const running = { ...listItem(backtestDone), status: "running", headline: null, finished_at: null };

afterEach(() => {
  vi.useRealTimers();
});

describe("Backtests", () => {
  it("start shows the new run as running and polls to done", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let runs: unknown[] = [];
    let sent: unknown;
    stubApi({
      ...STRATEGIES,
      "GET /api/backtests": () => runs,
      "POST /api/backtests": (body: unknown) => {
        sent = body;
        runs = [running];
        return new Status(202, { id: 7, status: "running" });
      },
    });
    renderAt("/backtests");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });

    expect(await screen.findByText("No backtests yet.")).toBeInTheDocument();
    await user.selectOptions(await screen.findByLabelText("Strategy"), "quality_discount");
    await user.type(screen.getByLabelText("Start date (optional)"), "2023-01-02");
    await user.click(screen.getByRole("button", { name: "Start backtest" }));

    expect(sent).toEqual({ strategy_id: "quality_discount", start: "2023-01-02" });
    const list = await screen.findByRole("list", { name: "Backtests" });
    const item = await within(list).findByRole("link", { name: /Pullback in an uptrend/ });
    expect(item).toHaveAttribute("href", "/backtests/7");
    expect(item).toHaveTextContent("Running");
    expect(item).toHaveTextContent("1 Jan 2024 to 30 Apr 2024");

    runs = [listItem(backtestDone)];
    await act(() => vi.advanceTimersByTimeAsync(2000));
    await vi.waitFor(() => expect(item).toHaveTextContent("Done"));
    expect(item).toHaveTextContent("2 periods, hit rate 50%, +1.2% a period vs Nifty");
  });

  it("409 on start shows the message", async () => {
    stubApi({
      ...STRATEGIES,
      "GET /api/backtests": [],
      "POST /api/backtests": new Status(409, { detail: "A backtest is already running." }),
    });
    renderAt("/backtests");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Start backtest" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A backtest is already running.");
  });

  it("a failed run shows Failed in the list", async () => {
    stubApi({
      ...STRATEGIES,
      "GET /api/backtests": [
        { ...listItem(backtestDone), status: "failed", headline: null, error: "Boom" },
      ],
    });
    renderAt("/backtests");
    const item = await screen.findByRole("link", { name: /Pullback in an uptrend/ });
    expect(item).toHaveTextContent("Failed");
  });
});

describe("Backtest detail", () => {
  it("shows stats, caveats and chart summary", async () => {
    stubApi({ "GET /api/backtests/7": backtestDone });
    renderAt("/backtests/7");

    expect(
      await screen.findByRole("heading", { name: "Pullback in an uptrend", level: 1 }),
    ).toBeInTheDocument();
    expect(screen.getByText("1 Jan 2024 to 30 Apr 2024, rebalanced monthly")).toBeInTheDocument();

    const stats = screen.getByRole("region", { name: "Results" });
    const stat = (label: string) => within(stats).getByText(label).parentElement;
    expect(stat("Periods")).toHaveTextContent("2");
    expect(stat("Periods")).toHaveTextContent("1 open and 1 in cash left out");
    expect(stat("Hit rate")).toHaveTextContent("50%");
    expect(stat("Average return")).toHaveTextContent("+2.0%");
    expect(stat("Average vs Nifty")).toHaveTextContent("+1.2%");
    expect(stat("Worst period")).toHaveTextContent("−3.0%");
    expect(stat("Worst period")).toHaveTextContent("1 Feb 2024");
    expect(stat("Total")).toHaveTextContent("+4.0%");
    expect(stat("Total")).toHaveTextContent("Nifty +1.6%");

    expect(screen.getByText(/survivorship bias/)).toBeInTheDocument();
    expect(screen.getByText("Charges and taxes are ignored.")).toBeInTheDocument();

    expect(await screen.findByText(/Starting from 100 on/)).toHaveTextContent(
      "Starting from 100 on 1 Jan 2024, the picks ended at 104.0 and the Nifty 50 at 101.6 " +
        "on 1 Mar 2024.",
    );

    const periods = screen.getByRole("table", { name: "Periods" });
    expect(
      within(periods).getByRole("row", {
        name: "1 Jan 2024 ALPHA, BETA up 7.0% up 1.0% Closed",
      }),
    ).toBeInTheDocument();
    expect(
      within(periods).getByRole("row", { name: /1 Mar 2024 None Cash – Cash/ }),
    ).toBeInTheDocument();
    expect(
      within(periods).getByRole("row", { name: /1 Apr 2024 ALPHA .* Open/ }),
    ).toBeInTheDocument();
  });

  it("a failed run shows its error", async () => {
    stubApi({
      "GET /api/backtests/7": {
        ...backtestDone,
        status: "failed",
        error: "Interrupted by a restart",
        summary: null,
        headline: null,
        periods: [],
      },
    });
    renderAt("/backtests/7");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The backtest failed: Interrupted by a restart",
    );
    expect(screen.queryByRole("region", { name: "Results" })).not.toBeInTheDocument();
  });

  it("a running backtest says so and polls until done", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let current: unknown = { ...backtestDone, status: "running", summary: null, periods: [] };
    stubApi({ "GET /api/backtests/7": () => current });
    renderAt("/backtests/7");

    expect(await screen.findByText(/This backtest is running/)).toBeInTheDocument();
    current = backtestDone;
    await act(() => vi.advanceTimersByTimeAsync(2000));
    expect(await screen.findByRole("region", { name: "Results" })).toBeInTheDocument();
    expect(screen.queryByText(/This backtest is running/)).not.toBeInTheDocument();
  });
});
