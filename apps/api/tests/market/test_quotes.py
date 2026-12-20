"""Delayed 1-minute prices: storing, reading and the prices job (Mock Trading Design §7.2)."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.modules.market.jobs import MarketRefresher, make_scheduler
from algo_trader.modules.market.models import DailyBar, IntradayBar, Quote
from algo_trader.modules.market.quotes import (
    MinuteBar,
    NoPrices,
    PricesJob,
    is_fresh,
    last_close_on,
    last_fetched,
    load_quotes,
    minute_bars_after,
    session_closes,
    should_run,
    store_bars,
    traded_on,
    trading_days,
)
from tests.market.conftest import small_fake
from tests.market.fakes import BlockingIntraday, Clock, FakeIntraday, minute_bars

IST = ZoneInfo("Asia/Kolkata")


def ist(d: int, h: int, m: int, s: int = 0) -> datetime:
    """A time in December 2026, in India. 18 Dec is a Friday, 21 Dec a Monday."""
    return datetime(2026, 12, d, h, m, s, tzinfo=IST)


def provider(*symbols: str) -> Callable[[], Awaitable[list[str]]]:
    async def symbols_() -> list[str]:
        return list(symbols)

    return symbols_


def job_for(
    db: AsyncSession, source: FakeIntraday | None, *symbols: str, now: datetime
) -> PricesJob:
    return PricesJob(async_sessionmaker(db.bind), source, provider(*symbols), clock=Clock(now))


async def add_daily(db: AsyncSession, symbol: str, closes: dict[date, float]) -> None:
    for day, close in closes.items():
        db.add(
            DailyBar(
                source="fake",
                symbol=symbol,
                date=day,
                open=close,
                high=close + 5,
                low=close - 5,
                close=close,
                adj_close=close,
                volume=1,
            )
        )
    await db.commit()


def test_should_run_ist() -> None:
    assert should_run(ist(21, 9, 14)) and should_run(ist(21, 15, 35))  # Monday, in the window
    assert not should_run(ist(21, 9, 13)) and not should_run(ist(21, 15, 36))
    assert should_run(ist(21, 15, 45)) and should_run(ist(21, 20, 0))  # every 15 minutes outside
    assert not should_run(ist(19, 10, 1)) and should_run(ist(19, 10, 15))  # Saturday
    assert should_run(datetime(2026, 12, 21, 3, 44, tzinfo=UTC))  # 09:14 in India


async def test_run_stores_bars_and_quote(db: AsyncSession) -> None:
    bars = pd.concat(
        [
            minute_bars("RELIANCE.NS", ist(18, 9, 15), [100, 101, 102]),
            minute_bars("^NSEI", ist(18, 9, 15), [24000, 24010, 24020]),
        ]
    )
    job = job_for(db, FakeIntraday(bars), "RELIANCE", now=ist(18, 9, 18))
    assert await job.run() == ["RELIANCE", "^NSEI"]

    q = await db.get(Quote, "RELIANCE")
    assert q is not None
    assert (q.price, q.open, q.high, q.low, q.volume) == (102, 99, 103, 98, 600)
    assert q.bar_at == ist(18, 9, 17)
    assert q.fetched_at == ist(18, 9, 18)
    count = select(func.count()).select_from(IntradayBar).where(IntradayBar.symbol == "RELIANCE")
    assert (await db.execute(count)).scalar_one() == 3
    assert job.last_success_at == ist(18, 9, 18)
    assert job.last_count == 2
    assert job.last_error is None


async def test_store_bars_upserts(db: AsyncSession) -> None:
    first = minute_bars("TCS", ist(18, 9, 15), [10, 11])
    later = minute_bars("TCS", ist(18, 9, 15), [10, 12, 13])
    await store_bars(db, "fake", first, ist(18, 9, 17))
    await store_bars(db, "fake", later, ist(18, 9, 18))
    count = select(func.count()).select_from(IntradayBar)
    assert (await db.execute(count)).scalar_one() == 3
    q = await db.get(Quote, "TCS", populate_existing=True)
    assert q is not None and q.price == 13 and q.bar_at == ist(18, 9, 17)


async def test_run_adds_nifty_and_maps_symbols(db: AsyncSession) -> None:
    fake = FakeIntraday(minute_bars("M&M.NS", ist(18, 9, 15), [3000]))
    job = job_for(db, fake, "M&M", now=ist(18, 9, 16))
    assert await job.run() == ["M&M"]
    assert fake.calls == [["M&M.NS", "^NSEI"]]
    assert await db.get(Quote, "M&M") is not None


async def test_empty_fetch_is_a_failure(db: AsyncSession) -> None:
    job = job_for(db, FakeIntraday(), "RELIANCE", now=ist(21, 10, 0))
    with pytest.raises(NoPrices):
        await job.run()
    assert job.last_error == "NoPrices: No prices came back from Yahoo."
    assert job.last_run_at == ist(21, 10, 0)
    assert job.last_success_at is None
    assert job.retry_at == ist(21, 10, 2)


async def test_backoff_after_failure(db: AsyncSession) -> None:
    fake = FakeIntraday(minute_bars("^NSEI", ist(21, 9, 15), [24000]))
    fake.error = RuntimeError("Yahoo is down")
    clock = Clock(ist(21, 10, 0))
    job = PricesJob(async_sessionmaker(db.bind), fake, provider(), clock=clock)

    await job.tick()  # fails at 10:00: the next try waits 2 minutes
    assert len(fake.calls) == 1 and job.retry_at == ist(21, 10, 2)
    clock.now = ist(21, 10, 1)
    await job.tick()
    assert len(fake.calls) == 1
    clock.now = ist(21, 10, 2)
    await job.tick()  # fails again: 4 minutes
    assert len(fake.calls) == 2 and job.retry_at == ist(21, 10, 6)
    assert job.last_error == "RuntimeError: Yahoo is down"

    fake.error = None
    clock.now = ist(21, 10, 6)
    await job.tick()  # works: back to every minute
    assert len(fake.calls) == 3 and job.retry_at is None and job.last_error is None
    clock.now = ist(21, 10, 7)
    await job.tick()
    assert len(fake.calls) == 4


async def test_backoff_caps_at_fifteen_minutes(db: AsyncSession) -> None:
    fake = FakeIntraday()
    clock = Clock(ist(21, 10, 0))
    job = PricesJob(async_sessionmaker(db.bind), fake, provider(), clock=clock)
    waits = []
    for _ in range(5):
        with pytest.raises(NoPrices):
            await job.run()
        assert job.retry_at is not None
        waits.append(int((job.retry_at - clock.now).total_seconds() // 60))
    assert waits == [2, 4, 8, 15, 15]


async def test_tick_outside_the_window_waits_for_the_quarter_hour(db: AsyncSession) -> None:
    fake = FakeIntraday(minute_bars("^NSEI", ist(18, 9, 15), [24000]))
    clock = Clock(ist(19, 10, 1))  # Saturday
    job = PricesJob(async_sessionmaker(db.bind), fake, provider(), clock=clock)
    await job.tick()
    assert fake.calls == []
    clock.now = ist(19, 10, 15)
    await job.tick()
    assert len(fake.calls) == 1


async def test_tick_skips_when_running(db: AsyncSession) -> None:
    fake = BlockingIntraday(minute_bars("^NSEI", ist(21, 9, 15), [24000]))
    job = job_for(db, fake, now=ist(21, 10, 0))
    first = asyncio.create_task(job.run())
    await asyncio.to_thread(fake.started.wait, 5)
    assert job.running
    await job.tick()
    fake.release.set()
    await first
    assert len(fake.calls) == 1
    assert not job.running


async def test_fetch_soon_runs_in_background(db: AsyncSession) -> None:
    fake = FakeIntraday(minute_bars("TCS.NS", ist(18, 9, 15), [3500]))
    job = job_for(db, fake, now=ist(18, 20, 0))
    job.fetch_soon(["TCS"])
    await job.wait()
    assert fake.calls == [["TCS.NS"]]
    assert await db.get(Quote, "TCS") is not None
    # An on-demand fetch is best effort: it doesn't change the job's status.
    assert job.last_run_at is None and job.last_success_at is None


async def test_fetch_soon_that_finds_nothing_is_not_a_failure(db: AsyncSession) -> None:
    job = job_for(db, FakeIntraday(), now=ist(18, 20, 0))
    job.fetch_soon(["TCS"])
    await job.wait()
    assert job.retry_at is None and job.last_error is None


async def test_fetch_soon_waits_out_the_backoff(db: AsyncSession) -> None:
    fake = FakeIntraday()
    job = job_for(db, fake, now=ist(21, 10, 0))
    with pytest.raises(NoPrices):
        await job.run()
    job.fetch_soon(["TCS"])
    await job.wait()
    assert fake.calls == [["^NSEI"]]


async def test_fetch_soon_asks_once_per_five_minutes(db: AsyncSession) -> None:
    """A stock Yahoo has nothing for isn't asked for again on every poll of the page."""
    fake = FakeIntraday()
    clock = Clock(ist(18, 10, 0))
    job = PricesJob(async_sessionmaker(db.bind), fake, provider(), clock=clock)
    job.fetch_soon(["ABB"])
    await job.wait()
    job.fetch_soon(["ABB", "TCS"])  # ABB was just asked for
    await job.wait()
    clock.now = ist(18, 10, 5)
    job.fetch_soon(["ABB"])
    await job.wait()
    assert fake.calls == [["ABB.NS"], ["TCS.NS"], ["ABB.NS"]]


async def test_viewed_stocks_join_the_job_for_ten_minutes(db: AsyncSession) -> None:
    fake = FakeIntraday(
        pd.concat(
            [
                minute_bars("TCS.NS", ist(18, 9, 15), [3500]),
                minute_bars("M&M.NS", ist(18, 9, 15), [3000]),
            ]
        )
    )
    clock = Clock(ist(18, 10, 0))
    job = PricesJob(async_sessionmaker(db.bind), fake, provider("M&M"), clock=clock)
    job.viewed(["TCS", "M&M"])
    assert await job.run() == ["M&M", "TCS"]
    clock.now = ist(18, 10, 10)
    assert job.recently_viewed() == ["TCS", "M&M"]
    clock.now = ist(18, 10, 11)
    assert await job.run() == ["M&M"]
    assert fake.calls == [["M&M.NS", "TCS.NS", "^NSEI"], ["M&M.NS", "^NSEI"]]


async def test_without_a_source_nothing_runs(db: AsyncSession) -> None:
    job = job_for(db, None, "RELIANCE", now=ist(21, 10, 0))
    assert await job.run() == []
    job.fetch_soon(["RELIANCE"])
    await job.wait()
    assert job.last_run_at is None


async def test_load_quotes_falls_back_to_daily_close(db: AsyncSession) -> None:
    await add_daily(db, "TCS.NS", {date(2026, 12, 16): 3400, date(2026, 12, 17): 3417})
    q = (await load_quotes(db, "fake", ["TCS"]))["TCS"]
    assert (q.kind, q.price, q.prev_close, q.close_date, q.as_of) == (
        "close",
        3417,
        3400,
        date(2026, 12, 17),
        None,
    )
    assert q.change == 17
    assert q.change_pct == pytest.approx(0.005)


async def test_prev_close_is_last_daily_close_before_session(db: AsyncSession) -> None:
    # During the session the daily cache ends on 17 Dec, the previous close.
    await add_daily(db, "RELIANCE.NS", {date(2026, 12, 16): 1200, date(2026, 12, 17): 1250})
    await store_bars(
        db, "fake", minute_bars("RELIANCE", ist(18, 9, 15), [1260, 1275]), ist(18, 9, 17)
    )
    q = (await load_quotes(db, "fake", ["RELIANCE"]))["RELIANCE"]
    assert (q.kind, q.price, q.prev_close) == ("minute", 1275, 1250)
    assert q.as_of == ist(18, 9, 16)
    assert (q.open, q.high, q.low, q.volume) == (1259, 1276, 1258, 300)
    assert q.change == 25
    assert q.change_pct == pytest.approx(0.02)


async def test_the_days_official_close_replaces_its_last_minute(db: AsyncSession) -> None:
    # After the 16:30 refresh, 18 Dec's daily bar is the exchange's close: it wins over the
    # last 1-minute price, so the header, the day-by-day table and P&L agree.
    await add_daily(
        db,
        "RELIANCE.NS",
        {date(2026, 12, 16): 1200, date(2026, 12, 17): 1250, date(2026, 12, 18): 1270},
    )
    await store_bars(
        db, "fake", minute_bars("RELIANCE", ist(18, 15, 28), [1260, 1275]), ist(18, 15, 31)
    )
    q = (await load_quotes(db, "fake", ["RELIANCE"]))["RELIANCE"]
    assert (q.kind, q.price, q.prev_close, q.close_date, q.as_of) == (
        "close",
        1270,
        1250,
        date(2026, 12, 18),
        None,
    )
    assert (q.open, q.high, q.low) == (1270, 1275, 1265)


async def test_no_history_gives_none(db: AsyncSession) -> None:
    q = (await load_quotes(db, "fake", ["ABB"]))["ABB"]
    assert (q.kind, q.price, q.prev_close, q.change, q.change_pct) == (
        "none",
        None,
        None,
        None,
        None,
    )


async def test_session_closes_are_the_latest_session(db: AsyncSession) -> None:
    await store_bars(db, "fake", minute_bars("TCS", ist(17, 15, 28), [10, 11]), ist(17, 16, 0))
    await store_bars(db, "fake", minute_bars("TCS", ist(18, 9, 15), [12, 13]), ist(18, 9, 17))
    assert await session_closes(db, "fake", "TCS") == [(ist(18, 9, 15), 12), (ist(18, 9, 16), 13)]
    assert await session_closes(db, "fake", "ABB") == []


async def test_old_intraday_bars_are_pruned(db: AsyncSession) -> None:
    now = ist(21, 10, 0)
    old = minute_bars("TCS", now - timedelta(days=8), [10])
    recent = minute_bars("TCS", now - timedelta(days=6), [11])
    await store_bars(db, "fake", pd.concat([old, recent]), now - timedelta(days=6))
    fake = FakeIntraday(minute_bars("^NSEI", ist(21, 9, 15), [24000]))
    await job_for(db, fake, now=now).run()
    rows = await db.execute(select(IntradayBar.at).where(IntradayBar.symbol == "TCS"))
    assert rows.scalars().all() == [now - timedelta(days=6)]


def test_scheduler_has_prices_job(db: AsyncSession) -> None:
    refresher = MarketRefresher(async_sessionmaker(db.bind), small_fake())
    assert make_scheduler(refresher).get_job("prices") is None
    prices = job_for(db, FakeIntraday(), now=ist(21, 10, 0))
    job = make_scheduler(refresher, prices).get_job("prices")
    assert job is not None
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert (fields["day_of_week"], fields["hour"], fields["minute"]) == ("*", "*", "*")
    assert str(job.trigger.timezone) == "Asia/Kolkata"
    assert job.max_instances == 1


async def test_is_fresh(db: AsyncSession) -> None:
    """A fresh price: a 1-minute bar from today's session, fetched under 3 minutes ago."""
    await store_bars(db, "fake", minute_bars("TCS", ist(18, 10, 58), [3400]), ist(18, 10, 59))
    q = (await load_quotes(db, "fake", ["TCS"]))["TCS"]
    assert q.fetched_at == ist(18, 10, 59)
    assert is_fresh(q, ist(18, 11, 1))
    assert not is_fresh(q, ist(18, 11, 2))  # fetched 3 minutes ago
    assert not is_fresh(q, ist(21, 9, 16))  # Monday: Friday's bar
    await add_daily(db, "INFY.NS", {date(2026, 12, 17): 1500})
    assert not is_fresh((await load_quotes(db, "fake", ["INFY"]))["INFY"], ist(18, 11, 0))


async def test_minute_bars_after_are_later_and_oldest_first(db: AsyncSession) -> None:
    both = pd.concat(
        [
            minute_bars("RELIANCE", ist(18, 10, 0), [1280, 1281, 1282, 1283]),
            minute_bars("TCS", ist(18, 10, 0), [3400, 3401]),
        ]
    )
    await store_bars(db, "fake", both, ist(18, 10, 5))
    after = {"RELIANCE": ist(18, 10, 1), "TCS": ist(18, 9, 0), "INFY": ist(18, 9, 0)}
    bars = await minute_bars_after(db, "fake", after)
    assert [b.at for b in bars["RELIANCE"]] == [ist(18, 10, 2), ist(18, 10, 3)]
    assert bars["RELIANCE"][0] == MinuteBar(ist(18, 10, 2), 1281.0, 1283.0, 1280.0, 1282.0)
    assert [b.close for b in bars["TCS"]] == [3400, 3401]
    assert bars["INFY"] == []
    assert await minute_bars_after(db, "fake", {}) == {}


async def test_trading_days_come_from_the_nifty50(db: AsyncSession) -> None:
    """A trading day is one with a Nifty 50 bar; a stock's bars alone don't make one."""
    bars = pd.concat(
        [
            minute_bars("^NSEI", ist(17, 15, 29), [26000]),
            minute_bars("^NSEI", ist(18, 9, 15), [26100, 26150]),
            minute_bars("RELIANCE", ist(21, 9, 15), [1290]),
        ]
    )
    await store_bars(db, "fake", bars, ist(21, 9, 16))
    assert await trading_days(db, "fake") == [date(2026, 12, 17), date(2026, 12, 18)]
    assert await traded_on(db, "fake", date(2026, 12, 18))
    assert not await traded_on(db, "fake", date(2026, 12, 21))
    assert await last_fetched(db, "^NSEI") == ist(21, 9, 16)
    assert await last_fetched(db, "INFY") is None
    assert await last_close_on(db, "fake", "^NSEI", date(2026, 12, 18)) == 26150
    assert await last_close_on(db, "fake", "^NSEI", date(2026, 12, 21)) is None


async def test_prices_job_calls_after_store(
    db: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    """After any fetch that stored bars (waiting orders are checked then); never raises."""
    calls: list[str] = []

    async def after() -> None:
        calls.append("checked")

    fake = FakeIntraday(minute_bars("TCS.NS", ist(18, 9, 15), [3500]))
    clock = Clock(ist(18, 10, 0))
    job = PricesJob(
        async_sessionmaker(db.bind), fake, provider("TCS"), clock=clock, after_store=after
    )
    assert await job.run() == ["TCS"]
    assert calls == ["checked"]
    assert await job.run(["INFY"]) == []  # on demand, and nothing came back
    assert calls == ["checked"]

    async def broken() -> None:
        raise RuntimeError("the engine broke")

    job.after_store = broken
    assert await job.run() == ["TCS"]
    assert job.last_error is None
    assert "the engine broke" in caplog.text
