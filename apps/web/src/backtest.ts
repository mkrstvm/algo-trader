// The backtest summary is an open object in the API schema; this is its shape (M3 engine).

export type CurvePoint = { date: string; picks: number; nifty: number };

export type Summary = {
  periods: number;
  hit_rate: number | null;
  cash_periods: number;
  open_periods: number;
  avg_pick_return: number | null;
  avg_benchmark_return: number | null;
  avg_excess_return: number | null;
  total_pick_return: number | null;
  total_benchmark_return: number | null;
  worst_period: { as_of: string; pick_return: number } | null;
  curve: CurvePoint[];
};

const STATUS: Record<string, string> = {
  running: "Running",
  done: "Done",
  failed: "Failed",
  closed: "Closed",
  open: "Open",
  cash: "Cash",
};

export const statusLabel = (status: string) => STATUS[status] ?? status;
