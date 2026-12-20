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


def test_nifty500_has_500_unique_yahoo_symbols() -> None:
    symbols = universe.nifty500()
    assert len(symbols) == 500
    assert len(set(symbols)) == 500
    assert all(s.endswith(".NS") for s in symbols)
    assert universe.NIFTY500_AS_OF == date(2026, 12, 18)


def test_every_nifty50_stock_is_known() -> None:
    assert all(universe.stock(universe.nse(s)) for s in universe.nifty50())


def test_nse_and_yahoo_round_trip() -> None:
    assert universe.nse("M&M.NS") == "M&M"
    assert universe.yahoo("M&M") == "M&M.NS"
    assert universe.nse("^NSEI") == universe.yahoo("^NSEI") == "^NSEI"


def test_stock_normalises_and_knows_names() -> None:
    assert universe.normalise(" reliance ") == "RELIANCE"
    tcs = universe.stock(" tcs")
    assert tcs == universe.Stock("TCS", "Tata Consultancy Services Ltd.", "Information Technology")
    assert universe.stock("NOPE") is None
    assert universe.stock("^NSEI") is None


def test_names_cover_the_nifty500_and_keep_nifty50_names() -> None:
    names = universe.names()
    # A watched stock outside the Nifty 50 is cached too, so it needs its name.
    assert names["ABB.NS"] == "ABB India Ltd."
    assert names["RELIANCE.NS"] == "Reliance Industries Ltd."
    assert names[universe.BENCHMARK] == "Nifty 50"
    assert all(s in names for s in universe.nifty500())
