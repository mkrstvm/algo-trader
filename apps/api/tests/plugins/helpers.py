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
