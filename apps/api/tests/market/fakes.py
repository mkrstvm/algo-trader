"""Test doubles for market data."""

import threading
from datetime import date, datetime, timedelta

import pandas as pd

from algo_trader.core.plugins import BAR_COLUMNS, INTRADAY_COLUMNS

TODAY = date(2026, 12, 11)  # a Friday


class Clock:
    """A clock the test moves by setting `now`."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class FakeSource:
    """In-memory data source: bars for each symbol on weekdays, up to `until`."""

    id = "fake"
    name = "Fake"

    def __init__(self, symbols: list[str], until: date = TODAY, history_days: int = 4000) -> None:
        self.until = until
        self.adj_factor = 1.0
        self.calls: list[tuple[list[str], date, date]] = []
        days = pd.bdate_range(TODAY - timedelta(days=history_days), TODAY + timedelta(days=30))
        self.bars = pd.DataFrame(
            [
                {
                    "symbol": s,
                    "date": d.date(),
                    "open": 100.0 + i,
                    "high": 101.0 + i,
                    "low": 99.0 + i,
                    "close": 100.5 + i,
                    "adj_close": 100.0 + i,
                    "volume": 1000 + i,
                }
                for s in symbols
                for i, d in enumerate(days)
            ],
            columns=list(BAR_COLUMNS),
        )

    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        self.calls.append((sorted(symbols), start, end))
        b = self.bars
        last = min(end, self.until)
        mask = b["symbol"].isin(symbols) & (b["date"] >= start) & (b["date"] <= last)
        out = b[mask].copy()
        out["adj_close"] = out["adj_close"] * self.adj_factor
        return out.reset_index(drop=True)

    def expected_rows(self, symbol: str, start: date, end: date) -> int:
        b = self.bars
        return int(((b["symbol"] == symbol) & (b["date"] >= start) & (b["date"] <= end)).sum())


class BlockingSource(FakeSource):
    """Waits in daily_bars until `release` is set (it runs in a worker thread)."""

    def __init__(self, symbols: list[str]) -> None:
        super().__init__(symbols, history_days=10)
        import threading

        self.release = threading.Event()

    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        self.release.wait(timeout=10)
        return super().daily_bars(symbols, start, end)


class FailingSource(FakeSource):
    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        raise RuntimeError("Yahoo is down")


class FrameSource:
    """Serves a fixed bar frame (any symbols) as data source "fake"."""

    id = "fake"
    name = "Fake"

    def __init__(self, bars: pd.DataFrame) -> None:
        self.bars = bars

    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        b = self.bars
        mask = b["symbol"].isin(symbols) & (b["date"] >= start) & (b["date"] <= end)
        return b[mask].reset_index(drop=True)


def nifty_market(n_symbols: int = 12) -> FrameSource:
    """The seeded random market under real Nifty 50 symbols, plus ^NSEI."""
    from algo_trader.modules.market import universe
    from tests.plugins.helpers import random_universe

    bars = random_universe(n_symbols=n_symbols + 1)
    names = {f"S{i:02d}.NS": s for i, s in enumerate(universe.nifty50()[:n_symbols])}
    names[f"S{n_symbols:02d}.NS"] = universe.BENCHMARK
    return FrameSource(bars.assign(symbol=bars["symbol"].map(names)))


def minute_bars(symbol: str, start: datetime, closes: list[float]) -> pd.DataFrame:
    """1-minute bars from `start` (aware), one per close, in INTRADAY_COLUMNS with UTC times.

    Each bar: open is close − 1, high close + 1, low close − 2; volume 100 times its number.
    """
    rows = [
        {
            "symbol": symbol,
            "at": pd.Timestamp(start + timedelta(minutes=i)).tz_convert("UTC"),
            "open": c - 1,
            "high": c + 1,
            "low": c - 2,
            "close": c,
            "volume": 100 * (i + 1),
        }
        for i, c in enumerate(closes)
    ]
    return pd.DataFrame(rows, columns=list(INTRADAY_COLUMNS))


class FakeIntraday:
    """1-minute bars from a fixed frame (source symbols), with the calls recorded."""

    id = "fake"
    name = "Fake"

    def __init__(self, bars: pd.DataFrame | None = None) -> None:
        self.bars = bars if bars is not None else pd.DataFrame(columns=list(INTRADAY_COLUMNS))
        self.calls: list[list[str]] = []
        self.error: Exception | None = None

    def intraday_bars(self, symbols: list[str]) -> pd.DataFrame:
        self.calls.append(list(symbols))
        if self.error is not None:
            raise self.error
        out: pd.DataFrame = self.bars[self.bars["symbol"].isin(symbols)].reset_index(drop=True)
        return out


class BlockingIntraday(FakeIntraday):
    """Waits in intraday_bars until `release` is set (it runs in a worker thread)."""

    def __init__(self, bars: pd.DataFrame | None = None) -> None:
        super().__init__(bars)
        self.started = threading.Event()
        self.release = threading.Event()

    def intraday_bars(self, symbols: list[str]) -> pd.DataFrame:
        self.started.set()
        self.release.wait(timeout=10)
        return super().intraday_bars(symbols)
