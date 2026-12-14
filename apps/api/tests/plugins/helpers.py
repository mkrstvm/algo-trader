"""Hand-built bar frames for strategy tests."""

from datetime import date

import pandas as pd

from algo_trader.core.plugins import BAR_COLUMNS


def bars_for(series: dict[str, list[float]], end: date = date(2026, 12, 11)) -> pd.DataFrame:
    """One bar per weekday ending at `end`; open/high/low/close all equal the given price."""
    frames = []
    for symbol, closes in series.items():
        days = pd.bdate_range(end=end, periods=len(closes))
        frames.append(
            pd.DataFrame(
                {
                    "symbol": symbol,
                    "date": [d.date() for d in days],
                    "open": closes,
                    "high": closes,
                    "low": closes,
                    "close": closes,
                    "adj_close": closes,
                    "volume": 1000,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)[list(BAR_COLUMNS)]


def random_universe(n_symbols: int = 40, days: int = 1800, seed: int = 7) -> pd.DataFrame:
    """A seeded random-walk market: each symbol has its own drift (-5% to +35% a year) and
    volatility (15% to 45%), so both strategies find picks on some dates."""
    import numpy as np

    rng = np.random.default_rng(seed)
    dates = [d.date() for d in pd.bdate_range(end=date(2026, 12, 11), periods=days)]
    frames = []
    for i in range(n_symbols):
        drift = rng.uniform(-0.05, 0.35) / 252
        vol = rng.uniform(0.15, 0.45) / np.sqrt(252)
        close = 100 * np.exp(np.cumsum(rng.normal(drift, vol, days)))
        spread = np.abs(rng.normal(0, vol, days)) * close
        adj = close * np.where(np.arange(days) < days // 2, 0.97, 1.0)  # one dividend
        frames.append(
            pd.DataFrame(
                {
                    "symbol": f"S{i:02d}.NS",
                    "date": dates,
                    "open": close,
                    "high": close + spread,
                    "low": close - spread,
                    "close": close,
                    "adj_close": adj,
                    "volume": rng.integers(1_000, 100_000, days),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)[list(BAR_COLUMNS)]
