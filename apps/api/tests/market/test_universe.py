from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market import universe
from algo_trader.modules.market.models import DailyBar


def test_nifty50_has_50_unique_ns_symbols() -> None:
    symbols = universe.nifty50()
    assert len(symbols) == 50
    assert len(set(symbols)) == 50
    assert all(s.endswith(".NS") for s in symbols)
    assert "RELIANCE.NS" in symbols
    assert "M&M.NS" in symbols


def test_benchmark_is_nsei() -> None:
    assert universe.BENCHMARK == "^NSEI"
    assert universe.NIFTY50_AS_OF == date(2026, 12, 13)


def _bar() -> DailyBar:
    return DailyBar(
        source="test",
        symbol="AAA.NS",
        date=date(2026, 12, 11),
        open=1.0,
        high=1.0,
        low=1.0,
        close=1.0,
        adj_close=1.0,
        volume=1,
    )


async def test_daily_bars_primary_key(db: AsyncSession) -> None:
    db.add(_bar())
    await db.commit()
    db.add(_bar())
    with pytest.raises(IntegrityError):
        await db.commit()
    await db.rollback()
