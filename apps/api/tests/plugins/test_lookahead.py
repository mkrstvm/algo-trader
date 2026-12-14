"""No strategy may read a bar after as_of (spec §2 anti-goals, §7).

For each strategy and several dates: ranking with the full history, with history cut at
as_of, and with every later bar replaced by wild values must give identical picks.
"""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from algo_trader.core import registry
from tests.plugins.helpers import random_universe

AS_OF_DATES = [
    date(2025, 6, 2),
    date(2025, 10, 15),
    date(2026, 1, 5),
    date(2026, 4, 1),
    date(2026, 7, 1),
    date(2026, 9, 30),
]


@pytest.fixture(scope="module")
def bars() -> pd.DataFrame:
    return random_universe()


def scramble_after(bars: pd.DataFrame, as_of: date) -> pd.DataFrame:
    out = bars.copy()
    later = out["date"] > as_of
    rng = np.random.default_rng(1)
    for col in ("open", "high", "low", "close", "adj_close"):
        out.loc[later, col] = out.loc[later, col] * rng.uniform(0.1, 10, int(later.sum()))
    out.loc[later, "volume"] = 0
    return out


@pytest.mark.parametrize("strategy_id", ["pullback_uptrend", "quality_discount"])
def test_rank_ignores_future_bars(bars: pd.DataFrame, strategy_id: str) -> None:
    strategy = registry.strategy(strategy_id)
    p = strategy.params()
    total_picks = 0
    for as_of in AS_OF_DATES:
        full = strategy.rank(bars, as_of, p)
        cut = strategy.rank(bars[bars["date"] <= as_of], as_of, p)
        wild = strategy.rank(scramble_after(bars, as_of), as_of, p)
        assert full == cut, as_of
        assert full == wild, as_of
        total_picks += len(full)
    assert total_picks > 0, "no picks on any date: the test would prove nothing"
