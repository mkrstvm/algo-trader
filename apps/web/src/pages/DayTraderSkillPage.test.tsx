import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { daytraderSkills, runOf } from "../daytraderFixtures";
import { Status, renderAt, stubApi } from "../test-utils";

afterEach(() => {
  vi.useRealTimers();
});

const SKILLS = { "GET /api/daytrader/skills": daytraderSkills };

describe("Day trader skill page", () => {
  it("runs the chosen action, polls, and shows the report", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let sent: unknown;
    let polls = 0;
    const done = runOf({
      id: 5,
      skill: "scanner",
      action: "daily",
      action_label: "Pre-market scan",
      stdout: "7 charts matched a setup\n  ICICIBANK  reclaimed the 20-day average\n",
      files_changed: ["watchlist.json"],
    });
    stubApi({
      ...SKILLS,
      "GET /api/daytrader/runs": [],
      "POST /api/daytrader/runs": (body: unknown) => {
        sent = body;
        return new Status(202, { id: 5, status: "running" });
      },
      "GET /api/daytrader/runs/5": () => {
        polls += 1;
        return polls < 2 ? { ...done, status: "running", stdout: "", finished_at: null } : done;
      },
    });
    renderAt("/daytrader/scanner");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });

    expect(await screen.findByRole("heading", { name: "Scanner" })).toBeInTheDocument();
    expect(screen.getByText(/Update the stock list once a day/)).toBeInTheDocument();
    const menu = screen.getByRole("radiogroup", { name: "What do you want to do?" });
    await user.click(within(menu).getByRole("radio", { name: /Pre-market scan/ }));
    expect(screen.getByLabelText("Hits to show")).toHaveValue(25);
    await user.click(screen.getByRole("button", { name: "Run" }));

    expect(sent).toEqual({ skill: "scanner", action: "daily", inputs: { show: 25 } });
    await act(() => vi.advanceTimersByTimeAsync(2500));
    expect(await screen.findByText(/7 charts matched a setup/)).toBeInTheDocument();
    expect(screen.getByText("Done")).toBeInTheDocument();
    expect(screen.getByText("Files updated: watchlist.json")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Next: News" })).toHaveAttribute(
      "href",
      "/daytrader/news",
    );
  });

  it("shows a 422 message next to the form", async () => {
    stubApi({
      ...SKILLS,
      "GET /api/daytrader/runs": [],
      "POST /api/daytrader/runs": new Status(422, {
        detail: [{ loc: ["symbol"], msg: "String should match pattern", type: "x" }],
      }),
    });
    renderAt("/daytrader/entry");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Stock"), "bad;");
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("String should match pattern");
  });

  it("sends the approve reply exactly as typed", async () => {
    let sent: unknown;
    stubApi({
      ...SKILLS,
      "GET /api/daytrader/runs": [],
      "POST /api/daytrader/runs": (body: unknown) => {
        sent = body;
        return new Status(409, { detail: "A day-trader run is already going." });
      },
    });
    renderAt("/daytrader/broker");
    const user = userEvent.setup();
    const menu = await screen.findByRole("radiogroup", { name: "What do you want to do?" });
    await user.click(within(menu).getByRole("radio", { name: /Approve \(paper\)/ }));
    await user.type(screen.getByLabelText("Type your reply (yes to approve)"), "sure");
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(sent).toEqual({
      skill: "broker",
      action: "approve",
      inputs: { index: 1, reply: "sure" },
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("already going");
  });

  it("says so for an unknown skill", async () => {
    stubApi({ ...SKILLS });
    renderAt("/daytrader/nope");
    expect(await screen.findByText("There is no skill called nope.")).toBeInTheDocument();
  });
});
