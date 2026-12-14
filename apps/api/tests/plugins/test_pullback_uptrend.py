from datetime import date

import pytest
from pydantic import ValidationError

from algo_trader.plugins.strategies.pullback_uptrend import PullbackParams, PullbackUptrend
from tests.plugins.helpers import bars_for

AS_OF = date(2026, 12, 11)
UP = [100.0 + 2 * i for i in range(30)]  # a steady uptrend to 158
# Small windows keep the hand-built series short. Defaults are tested in the look-ahead test.
SMALL = PullbackParams(sma_fast=3, sma_slow=10, rsi_period=3, high_window=5, turn_window=3)

PASS_A = [*UP, 154, 152, 153]  # RSI 47, dip 3.2%, trend +0.5%, bounce 0.7%
PASS_C = [*UP, 154, 151, 152.5]  # deepest dip (3.5%), biggest bounce (1.0%)
PASS_D = [*UP, 155, 152, 153]  # strongest trend (+0.6%)
RSI_TOO_HIGH = [*UP, 155, 153, 154]  # RSI 51, everything else passes

strategy = PullbackUptrend()


def test_passing_stock_is_picked_with_reasons() -> None:
    [pick] = strategy.rank(bars_for({"AAA.NS": PASS_A}), AS_OF, SMALL)
    assert pick.symbol == "AAA.NS"
    assert pick.score == 100
    assert pick.metrics["rsi"] == pytest.approx(47.2, abs=0.1)
    assert pick.metrics["close"] == 153
    assert pick.reasons == [
        "Uptrend: 0% above its 10-day average",
        "Dipped 3.2% from its 5-day high",
        "RSI 47: a recent dip",
        "Up 0.7% from its 3-day low",
    ]


def test_downtrend_is_filtered() -> None:
    down = [200.0 - 2 * i for i in range(30)] + [142, 141, 142]
    assert strategy.rank(bars_for({"AAA.NS": down}), AS_OF, SMALL) == []


def test_rsi_out_of_band_is_filtered() -> None:
    assert strategy.rank(bars_for({"AAA.NS": RSI_TOO_HIGH}), AS_OF, SMALL) == []


def test_dip_too_deep_is_filtered() -> None:
    p = SMALL.model_copy(update={"max_dip_pct": 3})
    assert strategy.rank(bars_for({"AAA.NS": PASS_A}), AS_OF, p) == []


def test_short_history_is_skipped() -> None:
    assert strategy.rank(bars_for({"AAA.NS": PASS_A[-9:]}), AS_OF, SMALL) == []


def test_stale_symbol_is_skipped() -> None:
    bars = bars_for({"AAA.NS": PASS_A}, end=date(2026, 11, 20))
    assert strategy.rank(bars, AS_OF, SMALL) == []


def test_weights_decide_the_order() -> None:
    bars = bars_for({"A.NS": PASS_A, "C.NS": PASS_C, "D.NS": PASS_D})
    by_dip = strategy.rank(bars, AS_OF, SMALL.model_copy(update={"w_trend": 0, "w_turn": 0}))
    assert by_dip[0].symbol == "C.NS"
    assert by_dip[0].score == 100
    by_trend = strategy.rank(bars, AS_OF, SMALL.model_copy(update={"w_dip": 0, "w_turn": 0}))
    assert [p.symbol for p in by_trend] == ["D.NS", "A.NS", "C.NS"]


def test_default_params_match_the_spec() -> None:
    p = PullbackParams()
    assert (p.sma_fast, p.sma_slow, p.rsi_period, p.rsi_min, p.rsi_max) == (50, 200, 14, 30, 50)
    assert (p.high_window, p.max_dip_pct, p.turn_window) == (20, 12, 5)
    assert (p.w_dip, p.w_trend, p.w_turn) == (0.4, 0.3, 0.3)
    assert (strategy.hold_days, strategy.horizon) == (20, "short")


@pytest.mark.parametrize(
    "bad",
    [
        {"rsi_min": 60, "rsi_max": 50},
        {"sma_fast": 200, "sma_slow": 100},
        {"w_dip": 0, "w_trend": 0, "w_turn": 0},
        {"w_dip": -0.1},
    ],
)
def test_params_validation(bad: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        PullbackParams.model_validate(bad)
