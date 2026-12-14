"""Indicator helpers (pandas only; no TA-Lib). Inputs are one symbol's rows, sorted by date."""

import math

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def adjusted(bars: pd.DataFrame) -> pd.DataFrame:
    """date, raw close, and adjusted close/high/low (high and low scaled by adj_close/close).

    Indicators use adjusted prices, so a split or dividend can't fake a dip or a trend.
    """
    factor = bars["adj_close"] / bars["close"]
    return pd.DataFrame(
        {
            "date": bars["date"].to_numpy(),
            "close": bars["close"].to_numpy(dtype="float64"),
            "adj_close": bars["adj_close"].to_numpy(dtype="float64"),
            "adj_high": (bars["high"] * factor).to_numpy(dtype="float64"),
            "adj_low": (bars["low"] * factor).to_numpy(dtype="float64"),
        }
    )


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def rsi(s: pd.Series, n: int) -> pd.Series:
    """Wilder's RSI: seeded with the simple average of the first n changes, then smoothed.

    100 when there were no losses, 50 when the price did not move at all.
    """
    values = s.to_numpy(dtype="float64")
    out = np.full(len(values), np.nan)
    if len(values) <= n:
        return pd.Series(out, index=s.index)
    change = np.diff(values)
    gain = np.clip(change, 0, None)
    loss = np.clip(-change, 0, None)
    avg_gain = gain[:n].mean()
    avg_loss = loss[:n].mean()
    for i in range(n, len(values)):
        if i > n:
            avg_gain = (avg_gain * (n - 1) + gain[i - 1]) / n
            avg_loss = (avg_loss * (n - 1) + loss[i - 1]) / n
        if avg_loss == 0:
            out[i] = 50.0 if avg_gain == 0 else 100.0
        else:
            out[i] = 100 - 100 / (1 + avg_gain / avg_loss)
    return pd.Series(out, index=s.index)


def rolling_max(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).max()


def rolling_min(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).min()


def cagr(start_value: float, end_value: float, years: float) -> float:
    return float((end_value / start_value) ** (1 / years) - 1)


def annual_volatility(s: pd.Series, n: int) -> float:
    """Standard deviation of the last n daily log returns, annualised."""
    rets = np.log(s.to_numpy(dtype="float64")[-(n + 1) :])
    diffs = np.diff(rets)
    if len(diffs) < 2:
        return math.nan
    return float(np.std(diffs, ddof=1) * math.sqrt(TRADING_DAYS_PER_YEAR))


def percentile_scores(components: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    """Per-column percentile rank (0-1, higher is better), weighted mean, times 100."""
    total = sum(weights.values())
    ranks = components.rank(pct=True, method="average")
    score = sum(ranks[col] * w for col, w in weights.items()) / total * 100
    return pd.Series(score, index=components.index, dtype="float64")
