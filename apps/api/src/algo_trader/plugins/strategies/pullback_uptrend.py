"""Pullback in an uptrend (short term, hold about 4 weeks). Spec §6.1."""

from datetime import date
from typing import Literal, Self

import pandas as pd
from pydantic import BaseModel, Field, model_validator

from algo_trader.core import indicators as ind
from algo_trader.core.plugins import Pick
from algo_trader.plugins.strategies._base import all_finite, ranked_picks, symbols_as_of


class PullbackParams(BaseModel):
    sma_fast: int = Field(50, ge=2, le=100, title="Fast average (days)")
    sma_slow: int = Field(200, ge=3, le=300, title="Slow average (days)")
    rsi_period: int = Field(14, ge=2, le=50, title="RSI period (days)")
    rsi_min: float = Field(30, ge=0, le=100, title="RSI at least")
    rsi_max: float = Field(50, ge=0, le=100, title="RSI at most")
    high_window: int = Field(20, ge=2, le=100, title="Recent high window (days)")
    max_dip_pct: float = Field(12, ge=1, le=50, title="Largest dip from the recent high (%)")
    turn_window: int = Field(5, ge=2, le=20, title="Bounce window (days)")
    w_dip: float = Field(0.4, ge=0, le=1, title="Weight: dip depth")
    w_trend: float = Field(0.3, ge=0, le=1, title="Weight: trend strength")
    w_turn: float = Field(0.3, ge=0, le=1, title="Weight: bounce")

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.sma_fast >= self.sma_slow:
            raise ValueError("The fast average must be shorter than the slow average")
        if self.rsi_min >= self.rsi_max:
            raise ValueError("RSI at least must be below RSI at most")
        if self.w_dip + self.w_trend + self.w_turn <= 0:
            raise ValueError("At least one weight must be above 0")
        return self


class PullbackUptrend:
    id = "pullback_uptrend"
    name = "Pullback in an uptrend"
    horizon: Literal["short"] = "short"
    summary = (
        "A stock in a healthy long-term uptrend that has had a short, normal dip and is "
        "starting to turn back up. The idea is to buy strength while it is briefly on sale."
    )
    params = PullbackParams
    # (step, rule) for the UI's rules table; {name} is filled from the params (spec §6.1).
    rules = (
        (
            "Filter: long trend up",
            "Close above its {sma_slow}-day average, and the {sma_fast}-day average above "
            "the {sma_slow}-day average",
        ),
        ("Filter: recent dip", "RSI({rsi_period}) between {rsi_min} and {rsi_max}"),
        ("Filter: not collapsing", "Close at most {max_dip_pct}% below its {high_window}-day high"),
        (
            "Score: dip depth",
            "Weight {w_dip}: 1 − close ÷ {high_window}-day high (deeper is better)",
        ),
        ("Score: trend strength", "Weight {w_trend}: {sma_fast}-day ÷ {sma_slow}-day average − 1"),
        ("Score: bounce", "Weight {w_turn}: close ÷ lowest low of the last {turn_window} days − 1"),
        ("Hold", "20 trading days (about 4 weeks)"),
    )
    hold_days = 20
    min_history_days = 210

    def rank(self, bars: pd.DataFrame, as_of: date, p: BaseModel) -> list[Pick]:
        assert isinstance(p, PullbackParams)  # noqa: S101 - the registry pairs them
        need = max(p.sma_slow, p.rsi_period + 1, p.high_window, p.turn_window)
        rows: dict[str, dict[str, float]] = {}
        comps: dict[str, dict[str, float]] = {}
        reasons: dict[str, list[str]] = {}
        for symbol, a in symbols_as_of(bars, as_of, need):
            px = a["adj_close"]
            close = float(px.iloc[-1])
            fast = float(ind.sma(px, p.sma_fast).iloc[-1])
            slow = float(ind.sma(px, p.sma_slow).iloc[-1])
            rsi = float(ind.rsi(px, p.rsi_period).iloc[-1])
            high = float(ind.rolling_max(a["adj_high"], p.high_window).iloc[-1])
            low = float(ind.rolling_min(a["adj_low"], p.turn_window).iloc[-1])
            m = {
                "close": float(a["close"].iloc[-1]),
                "sma_fast": fast,
                "sma_slow": slow,
                "above_sma_slow_pct": (close / slow - 1) * 100,
                "rsi": rsi,
                "dip_from_high_pct": (1 - close / high) * 100,
                "trend_pct": (fast / slow - 1) * 100,
                "up_from_low_pct": (close / low - 1) * 100,
            }
            if not all_finite(m):
                continue
            if not (close > slow and fast > slow):
                continue
            if not (p.rsi_min <= rsi <= p.rsi_max):
                continue
            if m["dip_from_high_pct"] > p.max_dip_pct:
                continue
            rows[symbol] = m
            comps[symbol] = {
                "dip": m["dip_from_high_pct"],
                "trend": m["trend_pct"],
                "turn": m["up_from_low_pct"],
            }
            reasons[symbol] = [
                f"Uptrend: {m['above_sma_slow_pct']:.0f}% above its {p.sma_slow}-day average",
                f"Dipped {m['dip_from_high_pct']:.1f}% from its {p.high_window}-day high",
                f"RSI {rsi:.0f}: a recent dip",
                f"Up {m['up_from_low_pct']:.1f}% from its {p.turn_window}-day low",
            ]
        weights = {"dip": p.w_dip, "trend": p.w_trend, "turn": p.w_turn}
        return ranked_picks(rows, comps, weights, reasons)
