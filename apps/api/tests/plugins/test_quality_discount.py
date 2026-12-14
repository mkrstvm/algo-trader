from datetime import date

import pytest
from pydantic import ValidationError

from algo_trader.plugins.strategies.quality_discount import QualityDiscount, QualityParams
from tests.plugins.helpers import bars_for

AS_OF = date(2026, 12, 11)
# Small windows keep the hand-built series short: a 1-year track record, a 20-day high.
SMALL = QualityParams(track_years=1, high_window=20, low_window=5, vol_window=20, drop_window=63)
YEAR = 270  # weekdays: a little over a year, so a bar exists before as_of - 365 days

strategy = QualityDiscount()


def series(
    growth: float = 0.60, drop: float = 0.20, bounce: float = 0.03, wiggle: float = 0.0
) -> list[float]:
    """Steady growth for a year, a `drop` over 12 days, then a `bounce` over the last 5 days."""
    daily = (1 + growth) ** (1 / 261)
    rise = YEAR - 17
    prices = [100 * daily**i * (1 + (wiggle if i % 2 else -wiggle)) for i in range(rise)]
    peak = prices[-1]
    prices += [peak * (1 - drop * (i + 1) / 12) for i in range(12)]
    low = prices[-1]
    prices += [low * (1 + bounce * (i + 1) / 5) for i in range(5)]
    return prices


def test_quality_stock_at_discount_is_picked() -> None:
    [pick] = strategy.rank(bars_for({"AAA.NS": series()}), AS_OF, SMALL)
    assert pick.symbol == "AAA.NS"
    assert pick.score == 100
    m = pick.metrics
    assert m["cagr_pct"] >= 10
    assert m["off_high_pct"] == pytest.approx(17.6, abs=0.1)
    assert m["above_low_pct"] >= 1
    assert len(pick.reasons) == 4
    assert pick.reasons[1] == "18% below its 20-day high"
    assert pick.reasons[0].startswith("Grew ") and pick.reasons[0].endswith(" a year over 1 years")


def test_52_week_wording_for_default_window() -> None:
    p = SMALL.model_copy(update={"high_window": 252})
    picks = strategy.rank(bars_for({"AAA.NS": series()}), AS_OF, p)
    assert picks[0].reasons[1].endswith("below its 52-week high")


def test_low_cagr_is_filtered() -> None:
    assert strategy.rank(bars_for({"AAA.NS": series(growth=0.05)}), AS_OF, SMALL) == []


def test_no_discount_is_filtered() -> None:
    assert strategy.rank(bars_for({"AAA.NS": series(drop=0.05)}), AS_OF, SMALL) == []


def test_falling_knife_is_filtered() -> None:
    p = SMALL.model_copy(update={"max_drop_3m_pct": 5})
    assert strategy.rank(bars_for({"AAA.NS": series()}), AS_OF, p) == []


def test_still_at_its_low_is_filtered() -> None:
    assert strategy.rank(bars_for({"AAA.NS": series(bounce=0.0)}), AS_OF, SMALL) == []


def test_not_enough_track_record_is_skipped() -> None:
    short = series()[-200:]  # under a year of bars
    assert strategy.rank(bars_for({"AAA.NS": short}), AS_OF, SMALL) == []


def test_steadier_stock_ranks_higher() -> None:
    bars = bars_for({"CALM.NS": series(), "BUMPY.NS": series(wiggle=0.01)})
    only_steady = SMALL.model_copy(update={"w_discount": 0, "w_growth": 0})
    picks = strategy.rank(bars, AS_OF, only_steady)
    assert [p.symbol for p in picks] == ["CALM.NS", "BUMPY.NS"]
    assert picks[0].metrics["volatility_pct"] < picks[1].metrics["volatility_pct"]


def test_flat_series_gives_no_pick_and_no_error() -> None:
    assert strategy.rank(bars_for({"AAA.NS": [100.0] * YEAR}), AS_OF, SMALL) == []


def test_default_params_match_the_spec() -> None:
    p = QualityParams()
    assert (p.track_years, p.min_cagr_pct, p.max_price_vs_high_pct) == (5, 10, 85)
    assert (p.high_window, p.max_drop_3m_pct, p.min_above_low_pct, p.low_window) == (
        252,
        25,
        1,
        20,
    )
    assert (p.w_discount, p.w_growth, p.w_steady) == (0.4, 0.35, 0.25)
    assert (strategy.hold_days, strategy.horizon) == (250, "long")


@pytest.mark.parametrize(
    "bad", [{"w_discount": 0, "w_growth": 0, "w_steady": 0}, {"max_price_vs_high_pct": 120}]
)
def test_params_validation(bad: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        QualityParams.model_validate(bad)
