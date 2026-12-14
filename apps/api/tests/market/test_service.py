from datetime import date, timedelta

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.core.plugins import BAR_COLUMNS
from algo_trader.modules.market import service
from algo_trader.modules.market.models import DailyBar
from tests.market.fakes import TODAY, FakeSource


async def count(db: AsyncSession, symbol: str | None = None) -> int:
    q = select(func.count()).select_from(DailyBar)
    if symbol:
        q = q.where(DailyBar.symbol == symbol)
    return int((await db.execute(q)).scalar_one())


async def test_first_refresh_loads_ten_years(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS"])
    result = await service.refresh(db, fake, ["AAA.NS"], TODAY)
    start = TODAY - timedelta(days=10 * 365)
    assert fake.calls == [(["AAA.NS"], start, TODAY)]
    assert await count(db) == fake.expected_rows("AAA.NS", start, TODAY)
    assert result.symbols_updated == ["AAA.NS"]
    assert result.symbols_failed == []


async def test_second_refresh_fetches_only_from_last_day(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS", "BBB.NS"], until=TODAY - timedelta(days=7))
    await service.refresh(db, fake, ["AAA.NS", "BBB.NS"], TODAY - timedelta(days=7))
    before = await count(db)
    last = date(2026, 12, 4)  # the Friday a week earlier
    fake.until = TODAY
    fake.calls.clear()
    await service.refresh(db, fake, ["AAA.NS", "BBB.NS"], TODAY)
    assert fake.calls == [(["AAA.NS", "BBB.NS"], last, TODAY)]
    assert await count(db) == before + 2 * 5  # Mon 7 to Fri 11 Dec, two symbols


async def test_refresh_twice_same_day_adds_nothing(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS"])
    await service.refresh(db, fake, ["AAA.NS"], TODAY)
    before = await count(db)
    result = await service.refresh(db, fake, ["AAA.NS"], TODAY)
    assert await count(db) == before
    assert result.symbols_reloaded == []
    assert result.symbols_failed == []


async def test_overlap_day_is_overwritten(db: AsyncSession) -> None:
    """A half-day bar stored during market hours is replaced by the final one."""
    fake = FakeSource(["AAA.NS"])
    await service.refresh(db, fake, ["AAA.NS"], TODAY)
    row = fake.bars["date"] == TODAY
    ratio = fake.bars.loc[row, "adj_close"].iloc[0] / fake.bars.loc[row, "close"].iloc[0]
    fake.bars.loc[row, "close"] = 200.0
    fake.bars.loc[row, "adj_close"] = 200.0 * ratio  # same ratio: no dividend, no reload
    result = await service.refresh(db, fake, ["AAA.NS"], TODAY)
    assert result.symbols_reloaded == []
    bar = await db.get(DailyBar, ("fake", "AAA.NS", TODAY))
    assert bar is not None
    await db.refresh(bar)
    assert bar.close == 200.0


async def test_dividend_triggers_full_reload(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS", "BBB.NS"])
    await service.refresh(db, fake, ["AAA.NS", "BBB.NS"], TODAY)
    fake.adj_factor = 0.98  # a dividend: every past adj_close shifts
    result = await service.refresh(db, fake, ["AAA.NS", "BBB.NS"], TODAY)
    assert result.symbols_reloaded == ["AAA.NS", "BBB.NS"]
    old_day = date(2023, 6, 1)
    bar = await db.get(DailyBar, ("fake", "AAA.NS", old_day))
    assert bar is not None
    await db.refresh(bar)
    expected = fake.daily_bars(["AAA.NS"], old_day, old_day).iloc[0]["adj_close"]
    assert abs(bar.adj_close - expected) < 1e-9


async def test_failed_symbol_does_not_block_others(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS"])
    result = await service.refresh(db, fake, ["AAA.NS", "BAD.NS"], TODAY)
    assert result.symbols_failed == ["BAD.NS"]
    assert result.symbols_updated == ["AAA.NS"]
    assert await count(db, "AAA.NS") > 0


async def test_reload_that_returns_nothing_keeps_history(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS"])
    await service.refresh(db, fake, ["AAA.NS"], TODAY)
    before = await count(db)
    fake.adj_factor = 0.98
    original = fake.daily_bars

    def overlap_only(symbols: list[str], start: date, end: date) -> pd.DataFrame:
        # The overlap fetch works; the full reload comes back empty (a Yahoo hiccup).
        return original(symbols, start, end) if start == TODAY else original([], start, end)

    fake.daily_bars = overlap_only  # type: ignore[method-assign]
    result = await service.refresh(db, fake, ["AAA.NS"], TODAY)
    assert await count(db) == before
    assert result.symbols_reloaded == []


async def test_load_bars_returns_range_inclusive(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS", "BBB.NS"])
    await service.refresh(db, fake, ["AAA.NS", "BBB.NS"], TODAY)
    out = await service.load_bars(db, "fake", ["AAA.NS"], date(2026, 12, 7), TODAY)
    assert tuple(out.columns) == BAR_COLUMNS
    assert list(out["date"]) == [date(2026, 12, d) for d in (7, 8, 9, 10, 11)]
    assert set(out["symbol"]) == {"AAA.NS"}


async def test_coverage(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS"])
    await service.refresh(db, fake, ["AAA.NS"], TODAY)
    [cov] = await service.coverage(db, "fake")
    assert cov.symbol == "AAA.NS"
    assert cov.last_date == TODAY
    assert cov.rows == await count(db)


async def test_six_year_cache_is_backfilled(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS"], history_days=4000)
    six_years = TODAY - timedelta(days=6 * 365)
    fake.bars = fake.bars[fake.bars["date"] >= six_years]
    await service.refresh(db, fake, ["AAA.NS"], TODAY)  # caches what exists: 6 years
    first = min(fake.bars["date"])
    fake.bars = FakeSource(["AAA.NS"], history_days=4000).bars  # older data now available
    fake.calls.clear()
    result = await service.refresh(db, fake, ["AAA.NS"], TODAY)
    ten_years = TODAY - timedelta(days=10 * 365)
    assert (["AAA.NS"], ten_years, first - timedelta(days=1)) in fake.calls
    assert result.symbols_backfilled == ["AAA.NS"]
    assert await count(db) == fake.expected_rows("AAA.NS", ten_years, TODAY)


async def test_backfill_not_repeated_when_history_is_full(db: AsyncSession) -> None:
    fake = FakeSource(["AAA.NS"], history_days=4000)
    await service.refresh(db, fake, ["AAA.NS"], TODAY)
    fake.calls.clear()
    result = await service.refresh(db, fake, ["AAA.NS"], TODAY)
    assert len(fake.calls) == 1  # just the overlap-day call
    assert result.symbols_backfilled == []


async def test_young_listing_is_not_an_error(db: AsyncSession) -> None:
    fake = FakeSource(["NEW.NS"], history_days=300)  # listed under a year ago
    await service.refresh(db, fake, ["NEW.NS"], TODAY)
    before = await count(db)
    result = await service.refresh(db, fake, ["NEW.NS"], TODAY)
    assert result.symbols_failed == []
    assert result.symbols_backfilled == []
    assert await count(db) == before
