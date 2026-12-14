"""Walk-forward backtest (spec §7). Pure: in-memory bars in, periods and a summary out.

On the first trading day D of each month, rank() sees only bars with date <= D. The top picks
are bought at D's adjusted close, equal weight, and sold hold_days trading days later (the
benchmark's calendar). Charges are ignored.
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

from algo_trader.core.plugins import Strategy


@dataclass(frozen=True)
class PickResult:
    symbol: str
    score: float
    entry: float
    exit: float | None
    ret: float | None


@dataclass(frozen=True)
class Period:
    as_of: date
    exit_date: date | None
    status: Literal["closed", "open", "cash"]
    picks: list[PickResult]
    pick_return: float | None
    benchmark_return: float | None


@dataclass(frozen=True)
class Result:
    periods: list[Period]
    summary: dict[str, Any]


def rebalance_dates(calendar: list[date], start: date, end: date) -> list[date]:
    """The first trading day of each month (the first calendar date in it), within [start, end]."""
    firsts: dict[tuple[int, int], date] = {}
    for d in sorted(calendar):
        firsts.setdefault((d.year, d.month), d)
    return [d for d in sorted(firsts.values()) if start <= d <= end]


def _mean(values: list[float]) -> float | None:
    return float(np.mean(values)) if values else None


def run_backtest(
    strategy: Strategy,
    params: BaseModel,
    bars: pd.DataFrame,
    benchmark: pd.DataFrame,
    start: date,
    end: date,
    *,
    top_n: int = 5,
    lookback_days: int = 3650,
) -> Result:
    calendar: list[date] = sorted(set(benchmark["date"]))
    pos = {d: i for i, d in enumerate(calendar)}
    # Adjusted closes on the benchmark calendar; a missing day carries the last price forward.
    px = (
        bars.pivot_table(index="date", columns="symbol", values="adj_close", aggfunc="last")
        .reindex(calendar)
        .ffill()
    )
    nifty = benchmark.set_index("date")["adj_close"].reindex(calendar).ffill()
    hold = strategy.hold_days
    by_date = bars.sort_values("date")
    dates = by_date["date"]

    periods: list[Period] = []
    for d in rebalance_dates(calendar, start, end):
        window = by_date[(dates > d - timedelta(days=lookback_days)) & (dates <= d)]
        picks = strategy.rank(window, d, params)[:top_n]
        i = pos[d]
        j = i + hold
        closed = j < len(calendar)
        exit_date = calendar[j] if closed else None
        bench_ret = float(nifty.iloc[j] / nifty.iloc[i] - 1) if closed else None
        if not picks:
            periods.append(Period(d, exit_date, "cash", [], None, bench_ret))
            continue
        results = []
        for p in picks:
            entry = float(px.iloc[i][p.symbol])
            exit_px = float(px.iloc[j][p.symbol]) if closed else None
            ret = exit_px / entry - 1 if exit_px is not None else None
            results.append(PickResult(p.symbol, p.score, entry, exit_px, ret))
        pick_ret = _mean([r.ret for r in results if r.ret is not None]) if closed else None
        periods.append(
            Period(d, exit_date, "closed" if closed else "open", results, pick_ret, bench_ret)
        )

    return Result(periods, _summary(periods, calendar, px, nifty, hold))


def _summary(
    periods: list[Period],
    calendar: list[date],
    px: pd.DataFrame,
    nifty: pd.Series,
    hold: int,
) -> dict[str, Any]:
    closed = [p for p in periods if p.status == "closed"]
    pick_rets = [p.pick_return for p in closed if p.pick_return is not None]
    bench_rets = [p.benchmark_return for p in closed if p.benchmark_return is not None]
    excess = [
        p.pick_return - p.benchmark_return
        for p in closed
        if p.pick_return is not None and p.benchmark_return is not None
    ]
    worst = min(closed, key=lambda p: p.pick_return or 0.0, default=None)
    curve = _curve(periods, calendar, px, nifty, hold)
    return {
        "periods": len(closed),
        "cash_periods": sum(p.status == "cash" for p in periods),
        "open_periods": sum(p.status == "open" for p in periods),
        "avg_pick_return": _mean(pick_rets),
        "avg_benchmark_return": _mean(bench_rets),
        "avg_excess_return": _mean(excess),
        "hit_rate": _mean([1.0 if x > 0 else 0.0 for x in excess]),
        "worst_period": None
        if worst is None
        else {"as_of": worst.as_of.isoformat(), "pick_return": worst.pick_return},
        "total_pick_return": curve[-1]["picks"] / 100 - 1 if curve else None,
        "total_benchmark_return": curve[-1]["nifty"] / 100 - 1 if curve else None,
        "curve": curve,
    }


def _curve(
    periods: list[Period],
    calendar: list[date],
    px: pd.DataFrame,
    nifty: pd.Series,
    hold: int,
) -> list[dict[str, Any]]:
    """Daily laddered portfolio: each period's picks are a buy-and-hold tranche for hold days.

    The portfolio's daily return is the mean of the tranches active that day (cash = 0 when
    none is), so overlapping holds (the long horizon keeps 12 at once) are counted honestly.
    """
    if not periods:
        return []
    pos = {d: i for i, d in enumerate(calendar)}
    first = pos[periods[0].as_of]
    total = np.zeros(len(calendar))
    active = np.zeros(len(calendar))
    for p in periods:
        if not p.picks:
            continue
        i = pos[p.as_of]
        j = min(i + hold, len(calendar) - 1)
        prices = px.iloc[i : j + 1][[r.symbol for r in p.picks]].to_numpy(dtype="float64")
        value = (prices / prices[0]).mean(axis=1)  # equal-weight buy and hold
        daily = value[1:] / value[:-1] - 1
        total[i + 1 : j + 1] += daily
        active[i + 1 : j + 1] += 1
    port = np.divide(total, active, out=np.zeros_like(total), where=active > 0)
    picks_line = 100 * np.cumprod(1 + port[first:])
    picks_line[0] = 100.0
    bench = nifty.to_numpy(dtype="float64")[first:]
    nifty_line = 100 * bench / bench[0]
    return [
        {"date": d.isoformat(), "picks": float(a), "nifty": float(b)}
        for d, a, b in zip(calendar[first:], picks_line, nifty_line, strict=True)
        if math.isfinite(a) and math.isfinite(b)
    ]
