"""The market refresh job: 16:30 IST on weekdays, plus "Refresh now" (spec §5.2).

The api runs as one process (Dockerfile), so one MarketRefresher guards against overlap.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core.plugins import DataSource
from algo_trader.modules.market import universe
from algo_trader.modules.market.quotes import PricesJob
from algo_trader.modules.market.service import RefreshResult, refresh

log = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")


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


def market_symbols() -> list[str]:
    return [*universe.nifty50(), universe.BENCHMARK]


class MarketRefresher:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        source: DataSource,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        after_refresh: AfterRefresh | None = None,
    ) -> None:
        self.after_refresh = after_refresh
        self.sessionmaker = sessionmaker
        self.source = source
        self.clock = clock
        self.last: RefreshStatus | None = None
        self._running = False
        self._task: asyncio.Task[None] | None = None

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
            day = today or self.clock().astimezone(IST).date()
            async with self.sessionmaker() as session:
                result = await refresh(session, self.source, market_symbols(), day)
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


def make_scheduler(refresher: MarketRefresher, prices: PricesJob | None = None) -> AsyncIOScheduler:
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
    return scheduler
