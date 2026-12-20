from datetime import UTC, date, datetime

import pandas as pd
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.modules.market.jobs import MarketRefresher, final_day, make_scheduler
from algo_trader.modules.market.models import DailyBar
from tests.market.conftest import ALL_SYMBOLS, small_fake
from tests.market.fakes import Clock, FakeSource


def test_scheduler_job_is_1630_ist_weekdays(db: AsyncSession) -> None:
    refresher = MarketRefresher(async_sessionmaker(db.bind), small_fake())
    job = make_scheduler(refresher).get_job("market_refresh")
    assert job is not None
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert (fields["day_of_week"], fields["hour"], fields["minute"]) == ("mon-fri", "16", "30")
    assert str(job.trigger.timezone) == "Asia/Kolkata"


@pytest.mark.parametrize(
    ("now", "day"),
    [
        (datetime(2026, 12, 18, 10, 29, tzinfo=UTC), date(2026, 12, 17)),  # 15:59 in India
        (datetime(2026, 12, 18, 10, 30, tzinfo=UTC), date(2026, 12, 18)),  # 16:00 in India
        (datetime(2026, 12, 14, 11, 0, tzinfo=UTC), date(2026, 12, 14)),  # 16:30 in India
        (datetime(2026, 12, 13, 20, 0, tzinfo=UTC), date(2026, 12, 13)),  # 01:30 on 14 Dec
    ],
)
def test_a_day_is_final_from_four_pm_in_india(now: datetime, day: date) -> None:
    assert final_day(now) == day


async def test_refresh_stops_at_the_last_final_day(db: AsyncSession) -> None:
    """11:00 in India on 18 Dec: 18 Dec's daily bar isn't final yet, so it isn't stored."""
    fake = small_fake()
    refresher = MarketRefresher(
        async_sessionmaker(db.bind),
        fake,
        clock=lambda: datetime(2026, 12, 18, 5, 30, tzinfo=UTC),
    )
    await refresher.run()
    assert {end for _, _, end in fake.calls} == {date(2026, 12, 17)}


async def test_load_history_stops_at_the_last_final_day(db: AsyncSession) -> None:
    fake = FakeSource(["ABB.NS"], history_days=10)
    clock = Clock(datetime(2026, 12, 18, 5, 0, tzinfo=UTC))  # 10:30 in India
    refresher = MarketRefresher(async_sessionmaker(db.bind), fake, clock=clock)
    refresher.load_history(["ABB.NS"])
    await refresher.wait_history()
    assert {end for _, _, end in fake.calls} == {date(2026, 12, 17)}


async def test_refresh_runs_hook_after_bars_are_saved(db: AsyncSession) -> None:
    seen: list[tuple[int, str]] = []

    async def hook(sessions: async_sessionmaker[AsyncSession], source_id: str) -> None:
        async with sessions() as s:
            rows = (await s.execute(select(func.count()).select_from(DailyBar))).scalar_one()
        seen.append((rows, source_id))

    refresher = MarketRefresher(async_sessionmaker(db.bind), small_fake(), after_refresh=hook)
    await refresher.run()
    assert len(seen) == 1
    assert seen[0][0] > 0
    assert seen[0][1] == "fake"


async def test_hook_failure_is_recorded(db: AsyncSession) -> None:
    async def hook(sessions: async_sessionmaker[AsyncSession], source_id: str) -> None:
        raise RuntimeError("boom")

    refresher = MarketRefresher(async_sessionmaker(db.bind), small_fake(), after_refresh=hook)
    result = await refresher.run()
    assert refresher.last is not None
    assert refresher.last.result == result
    assert refresher.last.error == "Screens failed: RuntimeError: boom"
    assert not refresher.running
    rows = (await db.execute(select(func.count()).select_from(DailyBar))).scalar_one()
    assert rows > 0


async def test_refresh_includes_watched_stocks(db: AsyncSession) -> None:
    fake = FakeSource([*ALL_SYMBOLS, "ABB.NS"], history_days=10)

    async def extra() -> list[str]:
        return ["ABB.NS"]

    refresher = MarketRefresher(async_sessionmaker(db.bind), fake, extra_symbols=extra)
    await refresher.run(today=date(2026, 12, 11))
    asked = {s for symbols, _, _ in fake.calls for s in symbols}
    assert "ABB.NS" in asked and "RELIANCE.NS" in asked


async def test_load_history_skips_cached_and_runs_once(db: AsyncSession) -> None:
    fake = FakeSource(["ABB.NS", "RELIANCE.NS"], history_days=10)
    db.add(
        DailyBar(
            source="fake",
            symbol="RELIANCE.NS",
            date=date(2026, 12, 10),
            open=1,
            high=1,
            low=1,
            close=1,
            adj_close=1,
            volume=1,
        )
    )
    await db.commit()
    refresher = MarketRefresher(async_sessionmaker(db.bind), fake)
    refresher.load_history(["ABB.NS", "RELIANCE.NS"])
    refresher.load_history(["ABB.NS"])  # already loading: not twice
    await refresher.wait_history()
    assert [symbols for symbols, _, _ in fake.calls] == [["ABB.NS"]]
    rows = await db.execute(select(DailyBar.symbol).where(DailyBar.symbol == "ABB.NS"))
    assert rows.scalars().first() == "ABB.NS"


async def test_load_history_failure_is_logged_and_retried_after_five_minutes(
    db: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    class Flaky(FakeSource):
        def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
            if not self.calls:
                self.calls.append((sorted(symbols), start, end))
                raise OSError("Yahoo is down")
            return super().daily_bars(symbols, start, end)

    fake = Flaky(["ABB.NS"], history_days=10)
    clock = Clock(datetime(2026, 12, 18, 5, 0, tzinfo=UTC))
    refresher = MarketRefresher(async_sessionmaker(db.bind), fake, clock=clock)
    refresher.load_history(["ABB.NS"])
    await refresher.wait_history()
    assert "Yahoo is down" in caplog.text
    refresher.load_history(["ABB.NS"])  # the page asks again at once: not yet
    await refresher.wait_history()
    assert len(fake.calls) == 1
    clock.now = datetime(2026, 12, 18, 5, 5, tzinfo=UTC)
    refresher.load_history(["ABB.NS"])
    await refresher.wait_history()
    assert len(fake.calls) == 2
    rows = await db.execute(select(func.count()).where(DailyBar.symbol == "ABB.NS"))
    assert rows.scalar_one() > 0
