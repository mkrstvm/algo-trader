"""The three plugin kinds (spec §5.1): data source, strategy and broker.

Adding a plugin means writing one file under `algo_trader.plugins` and adding one line to
`algo_trader.core.registry`.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import ClassVar, Literal, Protocol, runtime_checkable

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


# Columns of every 1-minute bar frame an IntradaySource returns.
INTRADAY_COLUMNS = ("symbol", "at", "open", "high", "low", "close", "volume")


@runtime_checkable
class IntradaySource(Protocol):
    """A data source that also has 1-minute bars (Mock Trading Design §7.2)."""

    id: str

    def intraday_bars(self, symbols: list[str]) -> pd.DataFrame:
        """The latest session's 1-minute bars for `symbols`, in the source's own symbols.

        Columns are INTRADAY_COLUMNS; `at` is the bar's start, a tz-aware UTC Timestamp. Rows
        without a price are left out, and a symbol the source can't find has no rows.
        """
        ...


@dataclass(frozen=True)
class Pick:
    symbol: str
    score: float  # 0 to 100
    metrics: dict[str, float] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


class Strategy(Protocol):
    # Read-only, so a plugin's plain class attributes (with narrower types) satisfy it.
    @property
    def id(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def horizon(self) -> Literal["short", "long"]: ...
    @property
    def summary(self) -> str:
        """One paragraph, shown in the UI."""
        ...

    @property
    def params(self) -> type[BaseModel]:
        """Defaults, bounds and labels: the UI builds its form from it."""
        ...

    @property
    def rules(self) -> Sequence[tuple[str, str]]:
        """(step, rule) rows for the UI's rules table; {param} placeholders get the values."""
        ...

    @property
    def hold_days(self) -> int:
        """Trading days a pick is meant to be held."""
        ...

    @property
    def min_history_days(self) -> int:
        """Trading days of history rank() needs before as_of."""
        ...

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
