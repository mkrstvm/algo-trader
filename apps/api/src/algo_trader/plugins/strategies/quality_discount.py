"""Quality at a discount (long term, hold about 1 year). Spec §6.2.

Price history alone can't tell a temporary dip from a broken business: Phase 0 has no
fundamentals, so these are candidates to research, not buys.
"""

from datetime import date, timedelta
from typing import Literal, Self

import pandas as pd
from pydantic import BaseModel, Field, model_validator

from algo_trader.core import indicators as ind
from algo_trader.core.plugins import Pick
from algo_trader.plugins.strategies._base import all_finite, ranked_picks, symbols_as_of


class QualityParams(BaseModel):
    track_years: int = Field(5, ge=1, le=10, title="Track record (years)")
    min_cagr_pct: float = Field(10, ge=0, le=50, title="Growth at least (% a year)")
    max_price_vs_high_pct: float = Field(85, ge=50, le=99, title="Price at most (% of high)")
    high_window: int = Field(252, ge=5, le=504, title="High window (days)")
    max_drop_3m_pct: float = Field(25, ge=1, le=80, title="3-month fall at most (%)")
    drop_window: int = Field(63, ge=5, le=126, title="3-month window (days)")
    min_above_low_pct: float = Field(1, ge=0, le=20, title="Above the recent low by at least (%)")
    low_window: int = Field(20, ge=2, le=100, title="Recent low window (days)")
    vol_window: int = Field(252, ge=10, le=504, title="Volatility window (days)")
    w_discount: float = Field(0.4, ge=0, le=1, title="Weight: discount")
    w_growth: float = Field(0.35, ge=0, le=1, title="Weight: growth")
    w_steady: float = Field(0.25, ge=0, le=1, title="Weight: steadiness")

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.w_discount + self.w_growth + self.w_steady <= 0:
            raise ValueError("At least one weight must be above 0")
        return self


class QualityDiscount:
    id = "quality_discount"
    name = "Quality at a discount"
    horizon: Literal["long"] = "long"
    summary = (
        "A stock that is cheap now compared with its recent past, but whose history shows "
        "steady growth, so it has a good chance of recovering. Guards skip stocks that look "
        "cheap because they are still falling. Price history can't tell a temporary dip from "
        "a broken business: treat these as candidates to research, not buys."
    )
    params = QualityParams
    # (step, rule) for the UI's rules table; {name} is filled from the params (spec §6.2).
    rules = (
        (
            "Filter: track record",
            "At least {track_years} years of data, growing at least {min_cagr_pct}% a year",
        ),
        (
            "Filter: discount",
            "Close at most {max_price_vs_high_pct}% of its {high_window}-day high",
        ),
        (
            "Guard: not a falling knife",
            "Return over the last {drop_window} days above −{max_drop_3m_pct}%, and close at "
            "least {min_above_low_pct}% above its {low_window}-day low",
        ),
        ("Score: discount", "Weight {w_discount}: 1 − close ÷ {high_window}-day high"),
        ("Score: growth", "Weight {w_growth}: growth a year over {track_years} years (CAGR)"),
        (
            "Score: steadiness",
            "Weight {w_steady}: lower volatility over {vol_window} days ranks higher",
        ),
        ("Hold", "250 trading days (about 1 year)"),
    )
    hold_days = 250
    min_history_days = 1260

    def rank(self, bars: pd.DataFrame, as_of: date, p: BaseModel) -> list[Pick]:
        assert isinstance(p, QualityParams)  # noqa: S101 - the registry pairs them
        need = max(p.high_window, p.drop_window + 1, p.low_window, p.vol_window + 1)
        track_start = as_of - timedelta(days=p.track_years * 365)
        rows: dict[str, dict[str, float]] = {}
        comps: dict[str, dict[str, float]] = {}
        reasons: dict[str, list[str]] = {}
        for symbol, a in symbols_as_of(bars, as_of, need):
            before = a[a["date"] <= track_start]
            if before.empty:
                continue  # not enough track record
            px = a["adj_close"]
            close = float(px.iloc[-1])
            base_date: date = before["date"].iloc[-1]
            years = (a["date"].iloc[-1] - base_date).days / 365.25
            growth = ind.cagr(float(before["adj_close"].iloc[-1]), close, years)
            high = float(ind.rolling_max(a["adj_high"], p.high_window).iloc[-1])
            low = float(ind.rolling_min(a["adj_low"], p.low_window).iloc[-1])
            m = {
                "close": float(a["close"].iloc[-1]),
                "cagr_pct": growth * 100,
                "off_high_pct": (1 - close / high) * 100,
                "return_3m_pct": (close / float(px.iloc[-1 - p.drop_window]) - 1) * 100,
                "above_low_pct": (close / low - 1) * 100,
                "volatility_pct": ind.annual_volatility(px, p.vol_window) * 100,
            }
            if not all_finite(m):
                continue
            if m["cagr_pct"] < p.min_cagr_pct:
                continue
            if close > p.max_price_vs_high_pct / 100 * high:
                continue
            if m["return_3m_pct"] <= -p.max_drop_3m_pct:
                continue
            if m["above_low_pct"] < p.min_above_low_pct:
                continue
            rows[symbol] = m
            comps[symbol] = {
                "discount": m["off_high_pct"],
                "growth": m["cagr_pct"],
                "steady": -m["volatility_pct"],
            }
            high_name = "52-week" if p.high_window == 252 else f"{p.high_window}-day"
            reasons[symbol] = [
                f"Grew {m['cagr_pct']:.0f}% a year over {p.track_years} years",
                f"{m['off_high_pct']:.0f}% below its {high_name} high",
                f"Not a falling knife: {m['return_3m_pct']:+.0f}% in 3 months, "
                f"{m['above_low_pct']:.1f}% above its {p.low_window}-day low",
                f"Volatility {m['volatility_pct']:.0f}% a year",
            ]
        weights = {"discount": p.w_discount, "growth": p.w_growth, "steady": p.w_steady}
        return ranked_picks(rows, comps, weights, reasons)
