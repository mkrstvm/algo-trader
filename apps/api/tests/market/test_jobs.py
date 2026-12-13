from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.modules.market.jobs import MarketRefresher, make_scheduler
from tests.market.conftest import small_fake


def test_scheduler_job_is_1630_ist_weekdays(db: AsyncSession) -> None:
    refresher = MarketRefresher(async_sessionmaker(db.bind), small_fake())
    job = make_scheduler(refresher).get_job("market_refresh")
    assert job is not None
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert (fields["day_of_week"], fields["hour"], fields["minute"]) == ("mon-fri", "16", "30")
    assert str(job.trigger.timezone) == "Asia/Kolkata"


async def test_today_is_the_ist_date(db: AsyncSession) -> None:
    """20:00 UTC on 13 Dec is already 14 Dec in India."""
    fake = small_fake()
    refresher = MarketRefresher(
        async_sessionmaker(db.bind),
        fake,
        clock=lambda: datetime(2026, 12, 13, 20, 0, tzinfo=UTC),
    )
    await refresher.run()
    assert {end for _, _, end in fake.calls} == {date(2026, 12, 14)}
