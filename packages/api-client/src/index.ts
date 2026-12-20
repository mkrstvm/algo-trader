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
export type Plugins = S["Plugins"];
export type DayTraderSkill = S["DayTraderSkillOut"];
export type DayTraderAction = S["DayTraderActionOut"];
export type DayTraderRunSummary = S["DayTraderRunSummary"];
export type DayTraderRun = S["DayTraderRunOut"];
export type DayTraderRunRequest = S["DayTraderRunRequest"];
export type DayTraderRunStarted = S["DayTraderRunStarted"];
export type DayTraderState = S["DayTraderStateOut"];
export type DayTraderLimits = S["DayTraderLimits"];
export type StockHit = S["StockHit"];
export type QuoteOut = S["QuoteOut"];
export type StockOut = S["StockOut"];
export type ChartPoint = S["ChartPoint"];
export type DayRow = S["DayRow"];
export type SessionOut = S["SessionOut"];
export type WatchlistOut = S["WatchlistOut"];
export type WatchlistItemOut = S["WatchlistItemOut"];
export type PricesJobOut = S["PricesJobOut"];
export type StockRange = StockOut["range"];
export type Balance = S["BalanceOut"];
export type SavingsEntry = S["EntryOut"];
export type EntriesPage = S["EntriesOut"];
export type OrderIn = S["OrderBody"];
export type OrderPreview = S["PreviewOut"];
export type OrderOut = S["OrderOut"];
export type PortfolioOut = S["PortfolioOut"];
export type PortfolioRow = S["RowOut"];
export type PortfolioSummary = S["SummaryOut"];
export type DayPnlOut = S["DayOut"];
export type StockPosition = S["PositionOut"];
export type PositionDay = S["PositionDayOut"];
export type TradingSettings = S["SettingsOut"];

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

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

/** A fetch that throws ApiError unless the status is 2xx. A 204 resolves to undefined. */
async function call<T>(method: Method, path: string, body?: unknown): Promise<T> {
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
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const enc = encodeURIComponent;

export const api = {
  getToday: () => call<TodayOut>("GET", "/api/screens/today"),
  getRun: (id: number) => call<ScreenRunOut>("GET", `/api/screens/runs/${id}`),
  runScreen: (req: RunRequest) => call<ScreenRunOut>("POST", "/api/screens/run", req),
  getStrategies: () => call<StrategyOut[]>("GET", "/api/strategies"),
  getMarketStatus: () => call<MarketStatus>("GET", "/api/market/status"),
  refreshMarket: () => call<S["RefreshStarted"]>("POST", "/api/market/refresh"),
  getBars: (symbol: string, days = 365) =>
    call<BarsOut>("GET", `/api/market/bars/${encodeURIComponent(symbol)}?days=${days}`),
  getPlugins: () => call<Plugins>("GET", "/api/plugins"),
  getDayTraderSkills: () => call<DayTraderSkill[]>("GET", "/api/daytrader/skills"),
  startDayTraderRun: (req: DayTraderRunRequest) =>
    call<DayTraderRunStarted>("POST", "/api/daytrader/runs", req),
  getDayTraderRuns: (skill?: string) =>
    call<DayTraderRunSummary[]>(
      "GET",
      skill ? `/api/daytrader/runs?skill=${encodeURIComponent(skill)}` : "/api/daytrader/runs",
    ),
  getDayTraderRun: (id: number) => call<DayTraderRun>("GET", `/api/daytrader/runs/${id}`),
  getDayTraderState: () => call<DayTraderState>("GET", "/api/daytrader/state"),
  getDayTraderConfig: () => call<DayTraderLimits>("GET", "/api/daytrader/config"),
  putDayTraderConfig: (limits: DayTraderLimits) =>
    call<DayTraderLimits>("PUT", "/api/daytrader/config", limits),
  searchStocks: (q: string) => call<StockHit[]>("GET", `/api/stocks/search?q=${enc(q)}`),
  getQuotes: (symbols: string[]) =>
    call<QuoteOut[]>("GET", `/api/quotes?symbols=${symbols.map(enc).join(",")}`),
  getStock: (symbol: string, range: StockRange) =>
    call<StockOut>("GET", `/api/stocks/${enc(symbol)}?range=${range}`),
  getStockDays: (symbol: string, limit = 30) =>
    call<DayRow[]>("GET", `/api/stocks/${enc(symbol)}/days?limit=${limit}`),
  getSession: () => call<SessionOut>("GET", "/api/market/session"),
  getWatchlists: () => call<WatchlistOut[]>("GET", "/api/watchlists"),
  createWatchlist: (name: string) => call<WatchlistOut>("POST", "/api/watchlists", { name }),
  renameWatchlist: (id: number, name: string) =>
    call<WatchlistOut>("PATCH", `/api/watchlists/${id}`, { name }),
  deleteWatchlist: (id: number) => call<void>("DELETE", `/api/watchlists/${id}`),
  addToWatchlist: (id: number, symbol: string) =>
    call<WatchlistOut>("POST", `/api/watchlists/${id}/items`, { symbol }),
  removeFromWatchlist: (id: number, symbol: string) =>
    call<WatchlistOut>("DELETE", `/api/watchlists/${id}/items/${enc(symbol)}`),
  getSavings: () => call<Balance>("GET", "/api/savings"),
  getSavingsEntries: (beforeId?: number) =>
    call<EntriesPage>(
      "GET",
      beforeId === undefined
        ? "/api/savings/entries"
        : `/api/savings/entries?before_id=${beforeId}`,
    ),
  addMoney: (paise: number) => call<Balance>("POST", "/api/savings/add", { amount_paise: paise }),
  takeOut: (paise: number) =>
    call<Balance>("POST", "/api/savings/take-out", { amount_paise: paise }),
  previewOrder: (order: OrderIn) => call<OrderPreview>("POST", "/api/orders/preview", order),
  placeOrder: (order: OrderIn) => call<OrderOut>("POST", "/api/orders", order),
  getOrders: () => call<OrderOut[]>("GET", "/api/orders"),
  cancelOrder: (id: number) => call<OrderOut>("POST", `/api/orders/${id}/cancel`),
  getPortfolio: () => call<PortfolioOut>("GET", "/api/portfolio"),
  getPortfolioDays: (limit = 30) => call<DayPnlOut[]>("GET", `/api/portfolio/days?limit=${limit}`),
  getStockPosition: (symbol: string) =>
    call<StockPosition>("GET", `/api/portfolio/stocks/${enc(symbol)}`),
  getTradingSettings: () => call<TradingSettings>("GET", "/api/trading/settings"),
  putTradingSettings: (settings: TradingSettings) =>
    call<TradingSettings>("PUT", "/api/trading/settings", settings),
};

/** GET /api/health. Resolves for 200 and 503 (both carry a Health body); throws otherwise. */
export async function getHealth(fetchFn: typeof fetch = fetch): Promise<Health> {
  const res = await fetchFn("/api/health", { headers: { Accept: "application/json" } });
  if (res.status !== 200 && res.status !== 503) {
    throw new Error(`Unexpected status ${res.status}`);
  }
  return (await res.json()) as Health;
}
