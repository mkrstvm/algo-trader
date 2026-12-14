import math
from collections.abc import Callable
from datetime import date, timedelta
from typing import Literal

import pandas as pd
import pytest
from pydantic import BaseModel

from algo_trader.core import registry
from algo_trader.core.plugins import BAR_COLUMNS, Pick
from algo_trader.modules.backtest.engine import rebalance_dates, run_backtest
from tests.plugins.helpers import random_universe


class NoParams(BaseModel):
    pass


class FixedStrategy:
    """Picks whatever `choose(as_of)` returns, among symbols that have a bar on as_of."""

    id = "fixed"
    name = "Fixed"
    horizon: Literal["short"] = "short"
    summary = "test"
    params = NoParams
    rules = (("Pick", "fixed symbols"),)
    min_history_days = 1

    def __init__(self, choose: Callable[[date], list[str]], hold_days: int = 3) -> None:
        self.choose = choose
        self.hold_days = hold_days
        self.seen_max: list[tuple[date, date]] = []

    def rank(self, bars: pd.DataFrame, as_of: date, p: BaseModel) -> list[Pick]:
        self.seen_max.append((as_of, max(bars["date"])))
        today = bars[bars["date"] == as_of]
        return [
            Pick(symbol=s, score=50, metrics={"close": 1.0}, reasons=["fixed"])
            for s in self.choose(as_of)
            if s in set(today["symbol"])
        ]


def frame(prices: dict[str, list[float]], days: list[date]) -> pd.DataFrame:
    rows = [
        {
            "symbol": s,
            "date": d,
            "open": p,
            "high": p,
            "low": p,
            "close": p,
            "adj_close": p,
            "volume": 1,
        }
        for s, ps in prices.items()
        for d, p in zip(days, ps, strict=True)
        if not math.isnan(p)
    ]
    return pd.DataFrame(rows, columns=list(BAR_COLUMNS))


def bench(values: list[float], days: list[date]) -> pd.DataFrame:
    return pd.DataFrame({"date": days, "adj_close": values})


def weekdays(start: date, n: int) -> list[date]:
    return [d.date() for d in pd.bdate_range(start, periods=n)]


def test_rebalance_dates_are_first_trading_day_of_month() -> None:
    cal = [date(2025, 12, 31), date(2026, 1, 2), date(2026, 1, 5), date(2026, 2, 2)]
    cal += [date(2026, 2, 3), date(2026, 3, 2)]
    assert rebalance_dates(cal, date(2025, 12, 1), date(2026, 2, 28)) == [
        date(2025, 12, 31),
        date(2026, 1, 2),
        date(2026, 2, 2),
    ]
    # A start in mid-month doesn't make a mid-month rebalance.
    assert rebalance_dates(cal, date(2026, 1, 3), date(2026, 3, 31)) == [
        date(2026, 2, 2),
        date(2026, 3, 2),
    ]


def test_period_returns_are_exact() -> None:
    days = weekdays(date(2026, 1, 1), 10)
    a = [100 * 1.01**k for k in range(10)]
    n = [100 * 1.005**k for k in range(10)]
    s = FixedStrategy(lambda d: ["A"])
    r = run_backtest(s, NoParams(), frame({"A": a}, days), bench(n, days), days[0], days[-1])
    [p] = r.periods
    assert p.status == "closed"
    assert p.as_of == days[0]
    assert p.exit_date == days[3]
    assert p.pick_return == pytest.approx(1.01**3 - 1)
    assert p.benchmark_return == pytest.approx(1.005**3 - 1)
    assert p.picks[0].entry == pytest.approx(100)
    assert p.picks[0].ret == pytest.approx(1.01**3 - 1)


def test_equal_weight_mean_of_picks() -> None:
    days = weekdays(date(2026, 1, 1), 10)
    a = [100 * 1.02**k for k in range(10)]
    b = [100.0] * 10
    s = FixedStrategy(lambda d: ["A", "B"])
    r = run_backtest(
        s, NoParams(), frame({"A": a, "B": b}, days), bench(b, days), days[0], days[-1]
    )
    assert r.periods[0].pick_return == pytest.approx((1.02**3 - 1) / 2)


def test_top_n_limits_picks() -> None:
    days = weekdays(date(2026, 1, 1), 10)
    flat = [100.0] * 10
    prices = {f"S{i}": flat for i in range(7)}
    s = FixedStrategy(lambda d: list(prices))
    r = run_backtest(s, NoParams(), frame(prices, days), bench(flat, days), days[0], days[-1])
    assert len(r.periods[0].picks) == 5


def test_open_period_excluded_from_summary() -> None:
    days = weekdays(date(2026, 1, 26), 8)  # Mon 26 Jan .. Wed 4 Feb
    a = [100.0 + k for k in range(8)]
    s = FixedStrategy(lambda d: ["A"], hold_days=5)
    r = run_backtest(s, NoParams(), frame({"A": a}, days), bench(a, days), days[0], days[-1])
    jan, feb = r.periods  # the calendar's first January day, and 2 Feb
    assert (jan.as_of, jan.status) == (date(2026, 1, 26), "closed")
    assert (feb.as_of, feb.status) == (date(2026, 2, 2), "open")  # 5 days later is past the data
    assert feb.pick_return is None
    assert feb.picks[0].entry == 105
    assert feb.picks[0].exit is None
    assert r.summary["periods"] == 1
    assert r.summary["open_periods"] == 1
    assert r.summary["avg_pick_return"] == pytest.approx(jan.pick_return)


def test_cash_period_when_no_picks() -> None:
    days = weekdays(date(2026, 1, 1), 30)  # Jan 1 .. Feb 11
    a = [100.0 + k for k in range(30)]
    s = FixedStrategy(lambda d: ["A"] if d.month == 1 else [])
    r = run_backtest(s, NoParams(), frame({"A": a}, days), bench(a, days), days[0], days[-1])
    jan, feb = r.periods
    assert (jan.status, feb.status) == ("closed", "cash")
    assert feb.pick_return is None
    assert feb.picks == []
    assert r.summary["periods"] == 1
    assert r.summary["cash_periods"] == 1


def test_missing_exit_bar_uses_last_before() -> None:
    days = weekdays(date(2026, 1, 1), 10)
    a = [100, 101, 102, 103, math.nan, 105, 106, 107, 108, 109]  # no bar on days[4]
    s = FixedStrategy(lambda d: ["A"], hold_days=4)
    flat = [100.0] * 10
    r = run_backtest(s, NoParams(), frame({"A": a}, days), bench(flat, days), days[0], days[-1])
    p = r.periods[0]
    assert p.exit_date == days[4]
    assert p.picks[0].exit == 103
    assert p.pick_return == pytest.approx(0.03)


def test_summary_metrics() -> None:
    # Three months; A beats the flat Nifty in Jan and Mar, loses in Feb.
    days = weekdays(date(2026, 1, 1), 64)  # 1 Jan .. 31 Mar
    a = [100.0] * 64
    jan, feb, mar = (days.index(date(2026, m, d)) for m, d in ((1, 1), (2, 2), (3, 2)))
    for i in range(jan + 3, 64):
        a[i] = 110.0  # Jan: +10%
    for i in range(feb + 3, 64):
        a[i] = 99.0  # Feb: 110 -> 99 = -10%
    for i in range(mar + 3, 64):
        a[i] = 103.95  # Mar: 99 -> 103.95 = +5%
    flat = [100.0] * 64
    s = FixedStrategy(lambda d: ["A"])
    r = run_backtest(s, NoParams(), frame({"A": a}, days), bench(flat, days), days[0], days[-1])
    sm = r.summary
    assert sm["periods"] == 3
    assert sm["hit_rate"] == pytest.approx(2 / 3)
    assert sm["avg_pick_return"] == pytest.approx((0.10 - 0.10 + 0.05) / 3)
    assert sm["avg_excess_return"] == pytest.approx((0.10 - 0.10 + 0.05) / 3)
    assert sm["worst_period"] == {"as_of": "2026-02-02", "pick_return": pytest.approx(-0.10)}


def test_curve_ladders_overlapping_tranches() -> None:
    # Two trading days per month, hold 3: tranches overlap.
    days = [date(2026, 1, 2), date(2026, 1, 5), date(2026, 2, 2), date(2026, 2, 3)]
    days += [date(2026, 3, 2), date(2026, 3, 3)]
    a = [100 * 1.1**k for k in range(6)]  # +10% a day
    b = [100.0] * 6  # flat
    s = FixedStrategy(lambda d: ["B"] if d.month == 2 else ["A"])
    r = run_backtest(
        s, NoParams(), frame({"A": a, "B": b}, days), bench(b, days), days[0], days[-1]
    )
    picks = [pt["picks"] for pt in r.summary["curve"]]
    # Day 1-2: Jan tranche (A) only. Day 3: Jan (A) + Feb (B). Day 4: Feb (B) only.
    # Day 5: Feb (B) + Mar (A).
    assert picks == pytest.approx([100, 110, 121, 127.05, 127.05, 133.4025])
    assert [pt["nifty"] for pt in r.summary["curve"]] == [100] * 6
    assert r.summary["total_pick_return"] == pytest.approx(0.334025)


def test_rank_never_sees_future_bars() -> None:
    days = weekdays(date(2025, 1, 1), 300)
    a = [100.0 + k for k in range(300)]
    s = FixedStrategy(lambda d: ["A"])
    run_backtest(s, NoParams(), frame({"A": a}, days), bench(a, days), days[0], days[-1])
    assert len(s.seen_max) >= 12
    assert all(seen <= as_of for as_of, seen in s.seen_max)


def test_lookback_limits_bars_given_to_rank() -> None:
    days = weekdays(date(2025, 1, 1), 300)
    a = [100.0 + k for k in range(300)]
    seen_min: list[date] = []

    class Spy(FixedStrategy):
        def rank(self, bars: pd.DataFrame, as_of: date, p: BaseModel) -> list[Pick]:
            seen_min.append(min(bars["date"]))
            return super().rank(bars, as_of, p)

    s = Spy(lambda d: ["A"])
    run_backtest(
        s, NoParams(), frame({"A": a}, days), bench(a, days), days[100], days[-1], lookback_days=30
    )
    assert seen_min
    assert all(m >= days[100] - timedelta(days=30) for m in seen_min)


@pytest.mark.parametrize("strategy_id", ["pullback_uptrend", "quality_discount"])
def test_real_strategies_run_on_random_universe(strategy_id: str) -> None:
    bars = random_universe(n_symbols=20)
    nifty = bars[bars["symbol"] == "S00.NS"][["date", "adj_close"]]
    strategy = registry.strategy(strategy_id)
    r = run_backtest(
        strategy,
        strategy.params(),
        bars,
        nifty,
        date(2025, 1, 1),
        date(2026, 12, 11),
        lookback_days=math.ceil(strategy.min_history_days * 365 / 250) + 30,
    )
    sm = r.summary
    assert sm["periods"] + sm["cash_periods"] + sm["open_periods"] == len(r.periods) == 24
    assert sm["periods"] > 0
    for key in ("avg_pick_return", "avg_benchmark_return", "avg_excess_return", "hit_rate"):
        assert math.isfinite(sm[key])
    assert all(math.isfinite(pt["picks"]) for pt in sm["curve"])
