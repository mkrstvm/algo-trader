"""The market refresh job: 16:30 IST on weekdays, plus "Refresh now" (spec §5.2).

The api runs as one process (Dockerfile), so one MarketRefresher guards against overlap.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core.plugins import DataSource
from algo_trader.modules.market import universe
from algo_trader.modules.market.models import DailyBar
from algo_trader.modules.market.quotes import PricesJob
from algo_trader.modules.market.service import RefreshResult, refresh

log = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
# A stock's history load is tried at most this often (a page showing it polls every few seconds).
HISTORY_RETRY = timedelta(minutes=5)
# A day's daily bar is final once NSE's closing and post-close sessions are over. Before then the
# day's prices are the 1-minute quotes, never a half-made daily bar.
DAY_FINAL_AT = time(16, 0)


class RefreshBusy(Exception):
    """A refresh is already running."""


@dataclass
class RefreshStatus:
    started_at: datetime
    finished_at: datetime | None = None
    result: RefreshResult | None = None
    error: str | None = None


# Runs after each successful refresh (main.py: both screens with default params).
type AfterRefresh = Callable[[async_sessionmaker[AsyncSession], str], Awaitable[None]]
type Symbols = Callable[[], Awaitable[list[str]]]


def final_day(now: datetime) -> date:
    """The last day whose daily bar is final: today in India from DAY_FINAL_AT, else yesterday."""
    t = now.astimezone(IST)
    return t.date() if t.time() >= DAY_FINAL_AT else t.date() - timedelta(days=1)


def market_symbols() -> list[str]:
    return [*universe.nifty50(), universe.BENCHMARK]


async def no_symbols() -> list[str]:
    return []


class MarketRefresher:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        source: DataSource,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        after_refresh: AfterRefresh | None = None,
        extra_symbols: Symbols = no_symbols,
    ) -> None:
        self.after_refresh = after_refresh
        # Yahoo symbols refreshed with the Nifty 50 (main.py: watched stocks outside it).
        self.extra_symbols = extra_symbols
        self.sessionmaker = sessionmaker
        self.source = source
        self.clock = clock
        self.last: RefreshStatus | None = None
        self._running = False
        self._task: asyncio.Task[None] | None = None
        self._history: set[str] = set()  # Yahoo symbols whose history is loading
        self._history_tasks: set[asyncio.Task[None]] = set()
        self._history_tried: dict[str, datetime] = {}  # Yahoo symbol -> its last load

    @property
    def running(self) -> bool:
        return self._running

    def _claim(self) -> None:
        # Synchronous check-and-set: no await between them, so two callers can't both pass.
        if self._running:
            raise RefreshBusy
        self._running = True

    async def run(self, today: date | None = None) -> RefreshResult:
        """Refresh now and wait for the result. Raises RefreshBusy if one is running."""
        self._claim()
        return await self._run(today)

    def start(self, today: date | None = None) -> None:
        """Start a refresh in the background. Raises RefreshBusy if one is running."""
        self._claim()

        async def background() -> None:
            try:
                await self._run(today)
            except Exception:  # noqa: S110 - already logged and kept in self.last
                pass

        self._task = asyncio.create_task(background())

    async def scheduled(self) -> None:
        try:
            await self.run()
        except RefreshBusy:
            log.info("market refresh: skipped, one is already running")
        except Exception:  # noqa: S110 - already logged and kept in self.last
            pass

    async def _run(self, today: date | None) -> RefreshResult:
        status = RefreshStatus(started_at=self.clock())
        self.last = status
        try:
            day = today or final_day(self.clock())
            symbols = list(dict.fromkeys([*market_symbols(), *await self.extra_symbols()]))
            async with self.sessionmaker() as session:
                result = await refresh(session, self.source, symbols, day)
            status.result = result
            if self.after_refresh is not None:
                try:
                    await self.after_refresh(self.sessionmaker, self.source.id)
                except Exception as e:
                    # The bars are saved; only the screens failed. Show it in the status.
                    status.error = f"Screens failed: {type(e).__name__}: {e}"
                    log.exception("screens after refresh failed")
            log.info(
                "market refresh: %d rows, %d reloaded, failed: %s",
                result.rows_written,
                len(result.symbols_reloaded),
                result.symbols_failed,
            )
            return result
        except Exception as e:
            status.error = f"{type(e).__name__}: {e}"
            log.exception("market refresh failed")
            raise
        finally:
            status.finished_at = self.clock()
            self._running = False

    def load_history(self, symbols: list[str]) -> None:
        """Fetch, in the background, the daily history of Yahoo symbols that have none yet.

        Symbols already loading, or tried in the last HISTORY_RETRY, are skipped. Failures are
        logged, and asking again after HISTORY_RETRY retries.
        """
        now = self.clock()
        todo = [
            s
            for s in dict.fromkeys(symbols)
            if s not in self._history
            and (s not in self._history_tried or now - self._history_tried[s] >= HISTORY_RETRY)
        ]
        if not todo:
            return
        self._history.update(todo)
        for s in todo:
            self._history_tried[s] = now
        task = asyncio.create_task(self._load_history(todo))
        self._history_tasks.add(task)
        task.add_done_callback(self._history_tasks.discard)

    async def _load_history(self, symbols: list[str]) -> None:
        try:
            async with self.sessionmaker() as session:
                cached = await session.scalars(
                    select(DailyBar.symbol)
                    .where(DailyBar.source == self.source.id, DailyBar.symbol.in_(symbols))
                    .distinct()
                )
                missing = sorted(set(symbols) - set(cached))
                if missing:
                    day = final_day(self.clock())
                    result = await refresh(session, self.source, missing, day)
                    log.info("history: %d rows for %s", result.rows_written, missing)
        except Exception:
            log.exception("history: loading %s failed", symbols)
        finally:
            self._history.difference_update(symbols)

    async def wait_history(self) -> None:
        """Wait for background history loads (tests)."""
        while self._history_tasks:
            await asyncio.gather(*self._history_tasks)


def make_scheduler(
    refresher: MarketRefresher,
    prices: PricesJob | None = None,
    broker_tick: Callable[[], Awaitable[None]] | None = None,
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=IST)
    scheduler.add_job(
        refresher.scheduled,
        CronTrigger(day_of_week="mon-fri", hour=16, minute=30, timezone=IST),
        id="market_refresh",
        coalesce=True,
        misfire_grace_time=3600,
    )
    if prices is not None:
        # Every minute; the job itself decides whether to fetch (quotes.should_run, back-off).
        scheduler.add_job(
            prices.tick,
            CronTrigger(minute="*", timezone=IST),
            id="prices",
            coalesce=True,
            max_instances=1,
            misfire_grace_time=30,
        )
    if broker_tick is not None:
        # Every minute: waiting orders, the intraday square-off and the close (all safe to repeat).
        scheduler.add_job(
            broker_tick,
            CronTrigger(minute="*", timezone=IST),
            id="broker",
            coalesce=True,
            max_instances=1,
            misfire_grace_time=30,
        )
    return scheduler
