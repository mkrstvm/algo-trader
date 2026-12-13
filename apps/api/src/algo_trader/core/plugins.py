"""The three plugin kinds (spec §5.1): data source, strategy and broker.

Adding a plugin means writing one file under `algo_trader.plugins` and adding one line to
`algo_trader.core.registry`.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import ClassVar, Literal, Protocol

import pandas as pd
from pydantic import BaseModel

# Columns of every bar frame a DataSource returns and the price cache stores.
BAR_COLUMNS = ("symbol", "date", "open", "high", "low", "close", "adj_close", "volume")
PRICE_COLUMNS = ("open", "high", "low", "close", "adj_close")


class DataSource(Protocol):
    id: str
    name: str

    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        """Daily bars for `symbols` from `start` to `end`, both inclusive.

        Columns are BAR_COLUMNS, `date` holds `datetime.date` values, and rows with any
        missing price are left out. A symbol the source can't find has no rows.
        """
        ...


@dataclass(frozen=True)
class Pick:
    symbol: str
    score: float  # 0 to 100
    metrics: dict[str, float] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


class Strategy(Protocol):
    id: str
    name: str
    horizon: Literal["short", "long"]
    summary: str  # one paragraph, shown in the UI
    params: type[BaseModel]  # defaults, bounds and labels: the UI builds its form from it
    hold_days: int  # trading days a pick is held in the backtest
    min_history_days: int

    def rank(self, bars: pd.DataFrame, as_of: date, p: BaseModel) -> list[Pick]:
        """Ranked picks for `as_of`. Must use only bars with date <= as_of."""
        ...


class Broker(Protocol):
    """Kite-shaped broker. Defined now; implemented in Phase 1 (paper) and Phase 2 (Kite)."""

    id: str
    name: str
    is_real_money: ClassVar[bool]

    def place_order(self, **order: object) -> object: ...
    def orders(self) -> object: ...
    def positions(self) -> object: ...
    def holdings(self) -> object: ...
    def margins(self) -> object: ...
