"""Plugin registry. Plugins are listed here explicitly: one line per plugin."""

from collections.abc import Iterable
from functools import cache
from typing import Protocol

from algo_trader.core.broker import Broker
from algo_trader.core.plugins import DataSource, Strategy
from algo_trader.plugins.brokers.paper import PaperBroker
from algo_trader.plugins.data.yahoo import YahooDataSource
from algo_trader.plugins.strategies.pullback_uptrend import PullbackUptrend
from algo_trader.plugins.strategies.quality_discount import QualityDiscount

DEFAULT_DATA_SOURCE = "yahoo"


class _HasId(Protocol):
    @property
    def id(self) -> str: ...


def build[T: _HasId](plugins: Iterable[T]) -> dict[str, T]:
    out: dict[str, T] = {}
    for p in plugins:
        if p.id in out:
            raise ValueError(f"duplicate plugin id: {p.id}")
        out[p.id] = p
    return out


@cache
def data_sources() -> dict[str, DataSource]:
    return build([YahooDataSource()])


@cache
def strategies() -> dict[str, Strategy]:
    return build([PullbackUptrend(), QualityDiscount()])


@cache
def brokers() -> dict[str, Broker]:
    return build([PaperBroker()])  # Phase 2 adds Kite, behind its own real-money switch


def data_source(source_id: str) -> DataSource:
    try:
        return data_sources()[source_id]
    except KeyError:
        raise KeyError(f"unknown data source: {source_id}") from None


def strategy(strategy_id: str) -> Strategy:
    try:
        return strategies()[strategy_id]
    except KeyError:
        raise KeyError(f"unknown strategy: {strategy_id}") from None
