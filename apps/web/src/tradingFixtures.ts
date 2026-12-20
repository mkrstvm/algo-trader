// Made-up practice-trading data for tests and the e2e smoke test. Not market data.
import type {
  Balance,
  DayPnlOut,
  OrderOut,
  PortfolioOut,
  PortfolioRow,
  StockPosition,
} from "@algo-trader/api-client";

/** ₹5,00,000 of practice money, nothing blocked. */
export const funded: Balance = {
  balance_paise: 50_000_000,
  blocked_paise: 0,
  available_paise: 50_000_000,
};

/** Ten shares of Reliance bought at ₹1,250 (so ₹1,284.50 now is +₹345). */
export const relianceHolding: PortfolioRow = {
  tradingsymbol: "RELIANCE",
  name: "Reliance Industries Ltd.",
  product: "CNC",
  shares: 10,
  avg_paise: 125_000,
  price_paise: 128_450,
  value_paise: 1_284_500,
  cost_paise: 1_250_000,
  pnl_paise: 34_500,
  pnl_pct: 0.0276,
  today_pnl_paise: 15_200,
  day_change_pct: 0.012,
};

const base = {
  exchange: "NSE",
  name: "Reliance Industries Ltd.",
  tradingsymbol: "RELIANCE",
  transaction_type: "BUY",
  product: "CNC",
  quantity: 10,
  tag: null,
  placed_at: "2026-12-18T05:30:00Z", // 11:00 am in India
  charges_paise: null,
} as const;

/** A limit buy at ₹1,200 that is still waiting, with its money blocked. */
export const waitingOrder: OrderOut = {
  ...base,
  order_id: 12,
  order_type: "LIMIT",
  price_paise: 120_000,
  trigger_price_paise: null,
  status: "OPEN",
  status_message: null,
  average_price_paise: null,
  filled_at: null,
  blocked_paise: 1_200_000,
};

/** A market buy that filled at ₹1,284.50. */
export const doneOrder: OrderOut = {
  ...base,
  order_id: 11,
  order_type: "MARKET",
  price_paise: null,
  trigger_price_paise: null,
  status: "COMPLETE",
  status_message: null,
  average_price_paise: 128_450,
  filled_at: "2026-12-18T05:30:00Z",
  charges_paise: 190,
  blocked_paise: 0,
};

export const portfolioOut: PortfolioOut = {
  summary: {
    invested_paise: 1_250_000,
    current_paise: 1_284_500,
    pnl_paise: 34_500,
    pnl_pct: 0.0276,
    today_pnl_paise: 15_200,
    today_pct: 0.012,
    realised_paise: 0,
    charges_paise: 190,
    overall_paise: 34_310,
    available_paise: 48_750_000,
  },
  holdings: [relianceHolding],
  intraday: [],
};

export const pnlDays: DayPnlOut[] = [
  { date: "2026-12-18", pnl_paise: 15_200, value_paise: 50_034_500 },
  { date: "2026-12-17", pnl_paise: -10_900, value_paise: 50_019_300 },
  { date: "2026-12-16", pnl_paise: 0, value_paise: 50_030_200 },
];

export const reliancePosition: StockPosition = {
  tradingsymbol: "RELIANCE",
  name: "Reliance Industries Ltd.",
  shares: 10,
  cost_paise: 1_250_000,
  avg_paise: 125_000,
  price_paise: 128_450,
  value_paise: 1_284_500,
  pnl_paise: 34_500,
  pnl_pct: 0.0276,
  today_pnl_paise: 15_200,
  days: [
    { date: "2026-12-18", shares: 10, pnl_paise: 15_200 },
    { date: "2026-12-17", shares: 10, pnl_paise: -10_900 },
  ],
};
