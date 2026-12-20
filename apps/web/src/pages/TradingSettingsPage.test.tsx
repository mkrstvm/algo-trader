import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { oneList, openSession } from "../marketFixtures";
import { Status, renderAt, stubApi } from "../test-utils";
import { funded } from "../tradingFixtures";

const base = {
  "GET /api/market/session": openSession,
  "GET /api/watchlists": oneList,
  "GET /api/savings": funded,
  "GET /api/trading/settings": { squareoff_at: "15:20" },
};

describe("Trading settings", () => {
  it("offers 3:00 pm to 3:25 pm in 5-minute steps and saves", async () => {
    const fetchMock = stubApi({
      ...base,
      "PUT /api/trading/settings": (body: unknown) => body,
    });
    renderAt("/trading-settings");
    const select = await screen.findByLabelText("Square-off time");
    expect(select).toHaveDisplayValue("3:20 pm");
    expect(
      within(select)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["3:00 pm", "3:05 pm", "3:10 pm", "3:15 pm", "3:20 pm", "3:25 pm"]);
    await userEvent.selectOptions(select, "3:10 pm");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Saved. Intraday shares will sell at 3:10 pm.",
    );
    const put = fetchMock.mock.calls.find(([, i]) => i?.method === "PUT");
    expect(JSON.parse(String(put?.[1]?.body))).toEqual({ squareoff_at: "15:10" });
  });

  it("shows a refusal in words", async () => {
    stubApi({
      ...base,
      "PUT /api/trading/settings": new Status(422, {
        detail: "Choose a time from 3:00 pm to 3:25 pm.",
      }),
    });
    renderAt("/trading-settings");
    await userEvent.click(await screen.findByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("Choose a time from 3:00 pm to 3:25 pm."),
    );
  });
});
