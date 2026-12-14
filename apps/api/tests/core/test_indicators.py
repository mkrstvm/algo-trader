import math
from datetime import date, timedelta

import pandas as pd
import pytest

from algo_trader.core import indicators as ind


def s(values: list[float]) -> pd.Series:
    return pd.Series(values, dtype="float64")


def test_sma() -> None:
    out = ind.sma(s([1, 2, 3, 4, 5]), 3)
    assert out.iloc[-1] == 4
    assert math.isnan(out.iloc[1])


def test_rsi_rising_is_100() -> None:
    assert ind.rsi(s([float(i) for i in range(1, 30)]), 14).iloc[-1] == 100


def test_rsi_flat_is_50() -> None:
    assert ind.rsi(s([10.0] * 30), 14).iloc[-1] == 50


def test_rsi_known_value() -> None:
    # Wilder RSI(3) by hand. Changes: +1, -2, +3, +1, -1.
    # Seed (first 3 changes): avg gain 4/3, avg loss 2/3.
    # Change 4 (+1): gain (4/3*2+1)/3 = 11/9, loss (2/3*2)/3 = 4/9.
    # Change 5 (-1): gain (11/9*2)/3 = 22/27, loss (4/9*2+1)/3 = 17/27.
    # RSI = 100 - 100/(1 + 22/17) = 56.41
    out = ind.rsi(s([10, 11, 9, 12, 13, 12]), 3)
    assert out.iloc[-1] == pytest.approx(56.41, abs=0.01)


def test_rolling_max_min_include_today() -> None:
    v = s([1, 5, 2, 3])
    assert ind.rolling_max(v, 2).iloc[-1] == 3
    assert ind.rolling_min(v, 3).iloc[-1] == 2


def test_cagr() -> None:
    assert ind.cagr(100, 200, 5) == pytest.approx(0.1487, abs=1e-4)


def test_annual_volatility_constant_is_zero() -> None:
    assert ind.annual_volatility(s([10.0] * 30), 20) == 0


def test_annual_volatility_known() -> None:
    # Alternating +x/-x log returns: stdev (ddof=1) ~= x for many points.
    import numpy as np

    x = 0.01
    rets = np.array([x, -x] * 50)
    prices = 100 * np.exp(np.cumsum(np.r_[0, rets]))
    vol = ind.annual_volatility(pd.Series(prices), 100)
    assert vol == pytest.approx(x * math.sqrt(252), rel=0.02)


def test_percentile_scores_single_row_is_100() -> None:
    out = ind.percentile_scores(pd.DataFrame({"a": [0.3]}, index=["X"]), {"a": 1.0})
    assert out["X"] == 100


def test_percentile_scores_dominant_row_is_100() -> None:
    comps = pd.DataFrame({"a": [3, 1, 2], "b": [30, 10, 20]}, index=["X", "Y", "Z"])
    out = ind.percentile_scores(comps, {"a": 0.6, "b": 0.4})
    assert out["X"] == 100
    assert out["Y"] == pytest.approx(100 / 3)
    assert out.idxmin() == "Y"


def test_adjusted_scales_high_low() -> None:
    bars = pd.DataFrame(
        {
            "symbol": ["A"] * 2,
            "date": [date(2026, 1, 1) + timedelta(days=i) for i in range(2)],
            "open": [10.0, 10.0],
            "high": [12.0, 12.0],
            "low": [8.0, 8.0],
            "close": [10.0, 10.0],
            "adj_close": [5.0, 10.0],
            "volume": [1, 1],
        }
    )
    out = ind.adjusted(bars)
    assert list(out["adj_high"]) == [6.0, 12.0]
    assert list(out["adj_low"]) == [4.0, 8.0]
    assert list(out["close"]) == [10.0, 10.0]
