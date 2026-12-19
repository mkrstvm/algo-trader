import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "./index";

function respond(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status })),
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("returns the parsed body", async () => {
    respond(200, { as_of: "2026-12-11", data_source: "yahoo", screens: [] });
    await expect(api.getToday()).resolves.toMatchObject({ as_of: "2026-12-11" });
  });

  it("throws ApiError with the detail string", async () => {
    respond(409, { detail: "No market data yet. Run a refresh first." });
    const err = await api.getToday().catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, detail: "No market data yet. Run a refresh first." });
  });

  it("joins a 422 validation list into one message", async () => {
    respond(422, {
      detail: [
        { loc: ["body"], msg: "Value error, RSI at least must be below RSI at most", type: "x" },
      ],
    });
    const err = await api.runScreen({ strategy_id: "pullback_uptrend" }).catch((e: unknown) => e);
    expect(err).toMatchObject({ status: 422, detail: "RSI at least must be below RSI at most" });
  });

  it("sends JSON bodies", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({}), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.runScreen({ strategy_id: "quality_discount" });
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/screens/run");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ strategy_id: "quality_discount" });
  });

  it("saves day-trader limits with PUT and lists runs for one skill", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify([]), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const limits = {
      budget: 50000,
      max_loss_per_trade_inr: 500,
      max_daily_loss_inr: 1500,
      max_trades_per_day: 3,
      no_entries_before: "09:30",
      no_entries_after: "14:45",
      product: "MIS" as const,
    };
    await api.putDayTraderConfig(limits);
    await api.getDayTraderRuns("broker");
    const [put, list] = fetchMock.mock.calls as unknown as [
      [string, RequestInit],
      [string, RequestInit],
    ];
    expect(put[0]).toBe("/api/daytrader/config");
    expect(put[1].method).toBe("PUT");
    expect(JSON.parse(put[1].body as string)).toEqual(limits);
    expect(list[0]).toBe("/api/daytrader/runs?skill=broker");
  });
  it("encodes symbols in paths", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({}), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.getStock("M&M", "1d");
    await api.getStockDays("M&M", 250);
    await api.removeFromWatchlist(3, "M&M");
    const urls = fetchMock.mock.calls.map((c) => (c as unknown as [string])[0]);
    expect(urls).toEqual([
      "/api/stocks/M%26M?range=1d",
      "/api/stocks/M%26M/days?limit=250",
      "/api/watchlists/3/items/M%26M",
    ]);
  });

  it("joins quote symbols", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify([]), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.getQuotes(["M&M", "TCS"]);
    await api.searchStocks("m&m");
    const urls = fetchMock.mock.calls.map((c) => (c as unknown as [string])[0]);
    expect(urls).toEqual(["/api/quotes?symbols=M%26M,TCS", "/api/stocks/search?q=m%26m"]);
  });

  it("sends PATCH and DELETE, and reads 204 as no body", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "DELETE"
        ? new Response(null, { status: 204 })
        : new Response(JSON.stringify({ id: 2, name: "Banks", items: [] }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await expect(api.renameWatchlist(2, "Banks")).resolves.toMatchObject({ name: "Banks" });
    await expect(api.deleteWatchlist(2)).resolves.toBeUndefined();
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls.map(([url, init]) => [init.method, url])).toEqual([
      ["PATCH", "/api/watchlists/2"],
      ["DELETE", "/api/watchlists/2"],
    ]);
    expect(JSON.parse(calls[0]?.[1].body as string)).toEqual({ name: "Banks" });
  });
});
