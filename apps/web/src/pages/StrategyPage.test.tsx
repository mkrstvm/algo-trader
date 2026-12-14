import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { pullbackRun, pullbackStrategy, qualityStrategy } from "../fixtures";
import { Status, renderAt, stubApi } from "../test-utils";

const STRATEGIES = { "GET /api/strategies": [pullbackStrategy, qualityStrategy] };

describe("Strategies", () => {
  it("lists each strategy with its horizon and summary", async () => {
    stubApi(STRATEGIES);
    renderAt("/strategies");
    const link = await screen.findByRole("link", { name: /Pullback in an uptrend/ });
    expect(link).toHaveAttribute("href", "/strategies/pullback_uptrend");
    expect(link).toHaveTextContent("Short term");
    expect(link).toHaveTextContent("holds 20 trading days");
    expect(link).toHaveTextContent("Strong stocks that dipped and are turning up.");
    expect(screen.getByRole("link", { name: /Quality at a discount/ })).toHaveTextContent(
      "Long term",
    );
  });

  it("form fields come from the schema with labels and bounds", async () => {
    stubApi(STRATEGIES);
    renderAt("/strategies/pullback_uptrend");

    const rsiMax = await screen.findByLabelText("RSI at most");
    expect(rsiMax).toHaveAttribute("type", "number");
    expect(rsiMax).toHaveAttribute("min", "0");
    expect(rsiMax).toHaveAttribute("max", "100");
    expect(rsiMax).toHaveAttribute("step", "0.1");
    expect(rsiMax).toHaveValue(50);
    expect(screen.getByLabelText("Fast average (days)")).toHaveAttribute("step", "1");
    expect(screen.getByLabelText("Weight: dip depth")).toHaveAttribute("step", "0.01");
    expect(screen.getByLabelText("Weight: dip depth")).toHaveValue(0.4);
  });

  it("rules table reflects edited values", async () => {
    stubApi(STRATEGIES);
    renderAt("/strategies/pullback_uptrend");
    const user = userEvent.setup();

    const rules = await screen.findByRole("table", { name: "Rules" });
    expect(
      within(rules).getByRole("row", { name: "Filter: recent dip RSI between 30 and 50" }),
    ).toBeInTheDocument();

    const rsiMax = screen.getByLabelText("RSI at most");
    await user.clear(rsiMax);
    await user.type(rsiMax, "45");
    expect(
      within(rules).getByRole("row", { name: "Filter: recent dip RSI between 30 and 45" }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Reset to defaults" }));
    expect(rsiMax).toHaveValue(50);
    expect(
      within(rules).getByRole("row", { name: "Filter: recent dip RSI between 30 and 50" }),
    ).toBeInTheDocument();
  });

  it("run now shows picks", async () => {
    let sent: unknown;
    stubApi({
      ...STRATEGIES,
      "POST /api/screens/run": (body: unknown) => {
        sent = body;
        return pullbackRun;
      },
    });
    renderAt("/strategies/pullback_uptrend");
    const user = userEvent.setup();

    const rsiMax = await screen.findByLabelText("RSI at most");
    await user.clear(rsiMax);
    await user.type(rsiMax, "45");
    await user.click(screen.getByRole("button", { name: "Run now" }));

    const result = await screen.findByRole("region", { name: "Result" });
    expect(sent).toEqual({
      strategy_id: "pullback_uptrend",
      params: { sma_fast: 50, rsi_min: 30, rsi_max: 45, w_dip: 0.4 },
    });
    expect(within(result).getByRole("link", { name: /Alpha Industries/ })).toHaveAttribute(
      "href",
      "/runs/11/ALPHA.NS",
    );
    expect(within(result).getByText("Only 2 stocks passed the filters.")).toBeInTheDocument();
  });

  it("422 shows the API message", async () => {
    stubApi({
      ...STRATEGIES,
      "POST /api/screens/run": new Status(422, {
        detail: [{ msg: "Value error, RSI at least must not be above RSI at most" }],
      }),
    });
    renderAt("/strategies/pullback_uptrend");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Run now" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "RSI at least must not be above RSI at most",
    );
    expect(screen.queryByRole("region", { name: "Result" })).not.toBeInTheDocument();
  });

  it("the Quality strategy carries the research notice", async () => {
    stubApi(STRATEGIES);
    renderAt("/strategies/quality_discount");
    expect(await screen.findByText(/temporary dip from a broken business/)).toBeInTheDocument();
  });
});
