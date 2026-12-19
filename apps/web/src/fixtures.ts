// Made-up API responses for tests. Names and numbers are invented, not market data.
import type {
  BarsOut,
  MarketStatus,
  ScreenRunOut,
  StrategyOut,
  TodayOut,
} from "@algo-trader/api-client";

export const pullbackRun: ScreenRunOut = {
  run_id: 11,
  strategy: {
    id: "pullback_uptrend",
    name: "Pullback in an uptrend",
    horizon: "short",
    hold_days: 20,
    summary: "Strong stocks that dipped and are turning up.",
  },
  as_of: "2026-12-11",
  data_source: "yahoo",
  created_at: "2026-12-11T11:05:00Z",
  params: {},
  note: "Only 2 stocks passed the filters.",
  picks: [
    {
      rank: 1,
      symbol: "ALPHA.NS",
      name: "Alpha Industries",
      price: 1240.5,
      score: 82.4,
      metrics: { close: 1240.5, rsi: 41.2, dip_from_high_pct: 6.3, trend_pct: 4.1 },
      reasons: [
        "Uptrend: 8% above its 200-day average",
        "Dipped 6.3% from its 20-day high",
        "RSI 41: a recent dip",
        "Up 2.1% from its 5-day low",
      ],
    },
    {
      rank: 2,
      symbol: "BETA.NS",
      name: "Beta Finance",
      price: 512.25,
      score: 40,
      metrics: { close: 512.25, rsi: 44 },
      reasons: ["Uptrend: 3% above its 200-day average", "Dipped 2.0% from its 20-day high"],
    },
  ],
};

export const qualityRun: ScreenRunOut = {
  run_id: 12,
  strategy: {
    id: "quality_discount",
    name: "Quality at a discount",
    horizon: "long",
    hold_days: 250,
    summary: "Long-run growers trading well below their high. Candidates to research, not buys.",
  },
  as_of: "2026-12-11",
  data_source: "yahoo",
  created_at: "2026-12-11T11:05:00Z",
  params: {},
  note: "No stocks passed the filters.",
  picks: [],
};

export const today: TodayOut = {
  as_of: "2026-12-11",
  data_source: "yahoo",
  screens: [pullbackRun, qualityRun],
};

export const idleStatus: MarketStatus = {
  source: "yahoo",
  running: false,
  last: null,
  symbols: [],
  prices: {
    last_run_at: null,
    last_success_at: null,
    last_error: null,
    symbols: 0,
    retry_at: null,
  },
};

/** 300 trading days of a gently rising made-up series, with averages where they exist. */
export function barsFor(symbol: string, name: string): BarsOut {
  const start = Date.UTC(2025, 9, 1);
  const bars = Array.from({ length: 300 }, (_, i) => {
    const adj = 1000 + i;
    return {
      date: new Date(start + i * 86_400_000).toISOString().slice(0, 10),
      close: adj + 10,
      adj_close: adj,
      sma50: i >= 49 ? adj - 24.5 : null,
      sma200: i >= 199 ? adj - 99.5 : null,
    };
  });
  return { symbol, name, bars };
}

export const pullbackStrategy: StrategyOut = {
  id: "pullback_uptrend",
  name: "Pullback in an uptrend",
  horizon: "short",
  hold_days: 20,
  min_history_days: 210,
  summary: "Strong stocks that dipped and are turning up.",
  params_schema: {
    title: "PullbackParams",
    type: "object",
    properties: {
      sma_fast: {
        title: "Fast average (days)",
        type: "integer",
        minimum: 2,
        maximum: 100,
        default: 50,
      },
      rsi_min: { title: "RSI at least", type: "number", minimum: 0, maximum: 100, default: 30 },
      rsi_max: { title: "RSI at most", type: "number", minimum: 0, maximum: 100, default: 50 },
      w_dip: { title: "Weight: dip depth", type: "number", minimum: 0, maximum: 1, default: 0.4 },
    },
  },
  defaults: { sma_fast: 50, rsi_min: 30, rsi_max: 50, w_dip: 0.4 },
  rules: [
    { step: "Filter: long trend up", rule: "Close above its {sma_fast}-day average" },
    { step: "Filter: recent dip", rule: "RSI between {rsi_min} and {rsi_max}" },
    { step: "Score: dip depth", rule: "Weight {w_dip}" },
  ],
};

export const qualityStrategy: StrategyOut = {
  ...pullbackStrategy,
  id: "quality_discount",
  name: "Quality at a discount",
  horizon: "long",
  hold_days: 250,
  summary: "Long-run growers trading well below their high.",
};
