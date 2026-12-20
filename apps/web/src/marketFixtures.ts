// Made-up prices for tests and the e2e smoke test. Not market data.
import type {
  DayRow,
  QuoteOut,
  SessionOut,
  StockOut,
  StockRange,
  WatchlistOut,
} from "@algo-trader/api-client";

export const niftyQuote: QuoteOut = {
  symbol: "^NSEI",
  name: "Nifty 50",
  price: 24612.3,
  prev_close: 24480.1,
  change: 132.2,
  change_pct: 0.0054,
  open: 24500,
  high: 24650,
  low: 24470,
  volume: 0,
  kind: "minute",
  as_of: "2026-12-18T06:12:00Z",
  close_date: null,
};

export const relianceQuote: QuoteOut = {
  symbol: "RELIANCE",
  name: "Reliance Industries Ltd.",
  price: 1284.5,
  prev_close: 1269.3,
  change: 15.2,
  change_pct: 0.012,
  open: 1270,
  high: 1290,
  low: 1268,
  volume: 1234567,
  kind: "minute",
  as_of: "2026-12-18T06:12:00Z", // 11:42 am in India
  close_date: null,
};

export const tcsQuote: QuoteOut = {
  symbol: "TCS",
  name: "Tata Consultancy Services Ltd.",
  price: 3366,
  prev_close: 3400,
  change: -34,
  change_pct: -0.01,
  open: 3398,
  high: 3401,
  low: 3350,
  volume: 50000,
  kind: "minute",
  as_of: "2026-12-18T06:12:00Z",
  close_date: null,
};

export const openSession: SessionOut = {
  status: "open",
  label: "Open",
  stale: false,
  last_update_at: "2026-12-18T06:13:05Z",
  nifty: niftyQuote,
};

export const closedSession: SessionOut = {
  ...openSession,
  status: "closed",
  label: "Closed · opens 9:15 am Monday",
};

export const staleSession: SessionOut = {
  ...openSession,
  stale: true,
  last_update_at: "2026-12-18T06:12:30Z", // 11:42 am
};

export const relianceHit = {
  symbol: "RELIANCE",
  name: "Reliance Industries Ltd.",
  industry: "Oil Gas & Consumable Fuels",
};
export const abbHit = { symbol: "ABB", name: "ABB India Ltd.", industry: "Capital Goods" };

export const abbQuote: QuoteOut = {
  ...relianceQuote,
  symbol: "ABB",
  name: "ABB India Ltd.",
  price: 5120,
  prev_close: 5100,
  change: 20,
  change_pct: 0.0039,
};

/** Daily closes for the month to 17 Dec 2026, rising from 1,240.50. */
const monthPoints = Array.from({ length: 22 }, (_, i) => {
  const d = new Date(Date.UTC(2026, 10, 18 + i));
  return { t: d.toISOString().slice(0, 10), close: 1240.5 + i };
}).filter((p) => ![0, 6].includes(new Date(`${p.t}T00:00:00Z`).getUTCDay()));

const todayPoints = [
  { t: "2026-12-18T03:45:00Z", close: 1270 }, // 9:15 am
  { t: "2026-12-18T06:12:00Z", close: 1284.5 }, // 11:42 am
];

export function relianceStock(range: StockRange = "1m", over: Partial<StockOut> = {}): StockOut {
  return {
    symbol: "RELIANCE",
    name: "Reliance Industries Ltd.",
    industry: "Oil Gas & Consumable Fuels",
    quote: relianceQuote,
    week52_low: 1115,
    week52_high: 1608,
    range,
    points: range === "1d" ? todayPoints : monthPoints,
    history_loading: false,
    ...over,
  };
}

export const relianceDays: DayRow[] = [
  { date: "2026-12-18", close: 1284.5, change: 15.2, change_pct: 0.012, so_far: true },
  { date: "2026-12-17", close: 1269.3, change: -10.9, change_pct: -0.0085, so_far: false },
  { date: "2026-12-16", close: 1280.2, change: null, change_pct: null, so_far: false },
];

export const oneList: WatchlistOut[] = [{ id: 1, name: "My watchlist", items: [] }];

export const twoLists: WatchlistOut[] = [
  {
    id: 1,
    name: "My watchlist",
    items: [
      { symbol: "RELIANCE", name: "Reliance Industries Ltd." },
      { symbol: "TCS", name: "Tata Consultancy Services Ltd." },
    ],
  },
  { id: 2, name: "Banks", items: [] },
];
