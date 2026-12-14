// Typed API client. The types in schema.ts are generated from the API's OpenAPI schema:
// run `pnpm --filter @algo-trader/api-client generate` after changing an API route or model.

import type { components } from "./schema";

type S = components["schemas"];

export type Health = S["Health"];
export type TodayOut = S["TodayOut"];
export type ScreenRunOut = S["ScreenRunOut"];
export type PickOut = S["PickOut"];
export type MarketStatus = S["MarketStatus"];
export type BarsOut = S["BarsOut"];
export type BarOut = S["BarOut"];
export type StrategyOut = S["StrategyOut"];
export type RunRequest = S["RunRequest"];
export type StartRequest = S["StartRequest"];
export type BacktestStarted = S["BacktestStarted"];
export type RunListItem = S["RunListItem"];
export type BacktestOut = S["RunOut"];
export type PeriodOut = S["PeriodOut"];
export type Plugins = S["Plugins"];

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

type ValidationItem = { msg?: unknown };

/** A plain sentence from FastAPI's `detail`: a string, or a 422 list of validation errors. */
function detailOf(data: unknown): string | undefined {
  if (typeof data !== "object" || data === null || !("detail" in data)) return undefined;
  const detail = (data as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = (detail as ValidationItem[])
      .map((d) => (typeof d.msg === "string" ? d.msg.replace(/^Value error, /, "") : ""))
      .filter(Boolean);
    if (msgs.length) return msgs.join(" ");
  }
  return undefined;
}

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail: string | undefined;
    try {
      detail = detailOf(await res.json());
    } catch {
      // not JSON: use the generic message
    }
    throw new ApiError(res.status, detail ?? "Something went wrong. Try again.");
  }
  return (await res.json()) as T;
}

export const api = {
  getToday: () => call<TodayOut>("GET", "/api/screens/today"),
  getRun: (id: number) => call<ScreenRunOut>("GET", `/api/screens/runs/${id}`),
  runScreen: (req: RunRequest) => call<ScreenRunOut>("POST", "/api/screens/run", req),
  getStrategies: () => call<StrategyOut[]>("GET", "/api/strategies"),
  getMarketStatus: () => call<MarketStatus>("GET", "/api/market/status"),
  refreshMarket: () => call<S["RefreshStarted"]>("POST", "/api/market/refresh"),
  getBars: (symbol: string, days = 365) =>
    call<BarsOut>("GET", `/api/market/bars/${encodeURIComponent(symbol)}?days=${days}`),
  getBacktests: () => call<RunListItem[]>("GET", "/api/backtests"),
  getBacktest: (id: number) => call<BacktestOut>("GET", `/api/backtests/${id}`),
  startBacktest: (req: StartRequest) => call<BacktestStarted>("POST", "/api/backtests", req),
  getPlugins: () => call<Plugins>("GET", "/api/plugins"),
};

/** GET /api/health. Resolves for 200 and 503 (both carry a Health body); throws otherwise. */
export async function getHealth(fetchFn: typeof fetch = fetch): Promise<Health> {
  const res = await fetchFn("/api/health", { headers: { Accept: "application/json" } });
  if (res.status !== 200 && res.status !== 503) {
    throw new Error(`Unexpected status ${res.status}`);
  }
  return (await res.json()) as Health;
}
