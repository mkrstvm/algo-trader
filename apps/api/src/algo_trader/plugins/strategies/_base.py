"""Helpers shared by the strategy plugins."""

import math
from collections.abc import Iterator
from datetime import date, timedelta

import pandas as pd

from algo_trader.core import indicators as ind
from algo_trader.core.plugins import Pick

# A symbol whose latest bar is older than this (a failed refresh, a suspension) is skipped.
MAX_STALENESS = timedelta(days=10)


def symbols_as_of(
    bars: pd.DataFrame, as_of: date, min_rows: int
) -> Iterator[tuple[str, pd.DataFrame]]:
    """Each symbol's adjusted bars up to and including as_of. Never yields later bars.

    Skips symbols with fewer than min_rows bars, or whose latest bar is stale.
    """
    visible = bars[bars["date"] <= as_of]
    for symbol, group in visible.groupby("symbol", sort=True):
        group = group.sort_values("date")
        if len(group) < min_rows or as_of - group["date"].iloc[-1] > MAX_STALENESS:
            continue
        yield str(symbol), ind.adjusted(group).reset_index(drop=True)


def all_finite(values: dict[str, float]) -> bool:
    return all(math.isfinite(v) for v in values.values())


def ranked_picks(
    rows: dict[str, dict[str, float]],
    components: dict[str, dict[str, float]],
    weights: dict[str, float],
    reasons: dict[str, list[str]],
) -> list[Pick]:
    """Score the passing symbols by percentile rank and return them best first."""
    if not rows:
        return []
    scores = ind.percentile_scores(pd.DataFrame.from_dict(components, orient="index"), weights)
    order = sorted(rows, key=lambda s: (-float(scores[s]), s))
    return [
        Pick(symbol=s, score=round(float(scores[s]), 2), metrics=rows[s], reasons=reasons[s])
        for s in order
    ]
