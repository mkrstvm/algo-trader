"""Run backtests in the background and store them. One at a time (the api is one process)."""

import asyncio
import logging
import math
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core import registry
from algo_trader.core.plugins import Strategy
from algo_trader.modules.backtest.engine import run_backtest
from algo_trader.modules.backtest.models import BacktestPeriod, BacktestRun
from algo_trader.modules.market import universe
from algo_trader.modules.market.service import load_bars
from algo_trader.modules.screener.service import lookback_days

log = logging.getLogger(__name__)

WINDOW_YEARS = {"short": 3, "long": 4}
CAVEATS = [
    "Charges and taxes are ignored.",
    "Today's Nifty 50 list is used for past dates (survivorship bias), which flatters results.",
]


class BacktestBusy(Exception):
    """A backtest is already running."""


def default_start(horizon: Literal["short", "long"], end: date) -> date:
    years = WINDOW_YEARS[horizon]
    try:
        return end.replace(year=end.year - years)
    except ValueError:  # 29 Feb
        return end.replace(year=end.year - years, day=28)


def _clean(value: Any) -> Any:
    """jsonb rejects NaN and inf: store them as null."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


class BacktestRunner:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], source_id: str) -> None:
        self.sessionmaker = sessionmaker
        self.source_id = source_id
        self._running = False
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._running

    async def mark_interrupted(self) -> None:
        """At startup: a run still marked running was cut off by a restart."""
        async with self.sessionmaker() as session:
            await session.execute(
                update(BacktestRun)
                .where(BacktestRun.status == "running")
                .values(
                    status="failed",
                    error="Interrupted by a restart",
                    finished_at=datetime.now(UTC),
                )
            )
            await session.commit()

    async def start(self, strategy: Strategy, params: BaseModel, start: date, end: date) -> int:
        if self._running:  # check and set with no await between: no double start
            raise BacktestBusy
        self._running = True
        try:
            async with self.sessionmaker() as session:
                run = BacktestRun(
                    strategy_id=strategy.id,
                    params=params.model_dump(mode="json"),
                    start=start,
                    end=end,
                    status="running",
                    data_source=self.source_id,
                )
                session.add(run)
                await session.commit()
                run_id = run.id
        except BaseException:
            self._running = False
            raise
        self._task = asyncio.create_task(self._run(run_id, strategy, params, start, end))
        return run_id

    async def _run(
        self, run_id: int, strategy: Strategy, params: BaseModel, start: date, end: date
    ) -> None:
        try:
            async with self.sessionmaker() as session:
                lookback = lookback_days(strategy)
                bars = await load_bars(
                    session,
                    self.source_id,
                    universe.nifty50(),
                    start - timedelta(days=lookback),
                    date.max,
                )
                # The calendar must reach back before start, or the first loaded day of a
                # partial month would count as that month's first trading day.
                bench = await load_bars(
                    session,
                    self.source_id,
                    [universe.BENCHMARK],
                    start - timedelta(days=lookback),
                    date.max,
                )
            # pandas work off the event loop, so the API stays responsive.
            result = await asyncio.to_thread(
                run_backtest,
                strategy,
                params,
                bars,
                bench[["date", "adj_close"]],
                start,
                end,
                lookback_days=lookback,
            )
            names = universe.names()
            async with self.sessionmaker() as session:
                run = await session.get(BacktestRun, run_id)
                assert run is not None  # noqa: S101 - created in start()
                run.periods = [
                    BacktestPeriod(
                        as_of=p.as_of,
                        exit_date=p.exit_date,
                        status=p.status,
                        picks=_clean(
                            [asdict(r) | {"name": names.get(r.symbol, r.symbol)} for r in p.picks]
                        ),
                        pick_return=_clean(p.pick_return),
                        benchmark_return=_clean(p.benchmark_return),
                    )
                    for p in result.periods
                ]
                run.summary = _clean(result.summary)
                run.status = "done"
                run.finished_at = datetime.now(UTC)
                await session.commit()
        except Exception as e:
            log.exception("backtest %s failed", run_id)
            async with self.sessionmaker() as session:
                await session.execute(
                    update(BacktestRun)
                    .where(BacktestRun.id == run_id)
                    .values(
                        status="failed",
                        error=f"{type(e).__name__}: {e}",
                        finished_at=datetime.now(UTC),
                    )
                )
                await session.commit()
        finally:
            self._running = False


def strategy_name(strategy_id: str) -> str:
    try:
        return registry.strategy(strategy_id).name
    except KeyError:
        return strategy_id
