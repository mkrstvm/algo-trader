"""Run a strategy for a date over the cached Nifty 50, store the top picks, serve them."""

import math
from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core import registry
from algo_trader.core.plugins import Strategy
from algo_trader.modules.market import universe
from algo_trader.modules.market.models import DailyBar
from algo_trader.modules.market.service import load_bars
from algo_trader.modules.screener.models import ScreenPick, ScreenRun

TOP_N = 5


class StrategyRef(BaseModel):
    id: str
    name: str
    horizon: Literal["short", "long"]
    summary: str
    hold_days: int


class PickOut(BaseModel):
    rank: int
    symbol: str
    name: str
    price: float
    score: float
    metrics: dict[str, float]
    reasons: list[str]


class ScreenRunOut(BaseModel):
    run_id: int
    strategy: StrategyRef
    as_of: date
    data_source: str
    created_at: datetime
    params: dict[str, Any]
    picks: list[PickOut]
    note: str | None


class TodayOut(BaseModel):
    as_of: date
    data_source: str
    screens: list[ScreenRunOut]


def note_for(n: int, top_n: int = TOP_N) -> str | None:
    """Fewer than top_n picks is said out loud, never padded (spec §6)."""
    if n >= top_n:
        return None
    if n == 0:
        return "No stocks passed the filters."
    return f"Only {n} stock{'s' if n > 1 else ''} passed the filters."


def lookback_days(strategy: Strategy) -> int:
    """Calendar days of bars to load for min_history_days trading days."""
    return math.ceil(strategy.min_history_days * 365 / 250) + 30


def _out(run: ScreenRun) -> ScreenRunOut:
    s = registry.strategy(run.strategy_id)
    names = universe.names()
    return ScreenRunOut(
        run_id=run.id,
        strategy=StrategyRef(
            id=s.id, name=s.name, horizon=s.horizon, summary=s.summary, hold_days=s.hold_days
        ),
        as_of=run.as_of,
        data_source=run.data_source,
        created_at=run.created_at,
        params=run.params,
        picks=[
            PickOut(
                rank=p.rank,
                symbol=p.symbol,
                name=names.get(p.symbol, p.symbol),
                price=p.price,
                score=p.score,
                metrics=p.metrics,
                reasons=p.reasons,
            )
            for p in run.picks
        ],
        note=note_for(len(run.picks)),
    )


async def latest_date(session: AsyncSession, source_id: str) -> date | None:
    """The latest cached trading day: the benchmark's last bar."""
    return (
        await session.execute(
            select(func.max(DailyBar.date)).where(
                DailyBar.source == source_id, DailyBar.symbol == universe.BENCHMARK
            )
        )
    ).scalar_one_or_none()


async def run_screen(
    session: AsyncSession,
    strategy: Strategy,
    params: BaseModel,
    as_of: date,
    source_id: str,
    top_n: int = TOP_N,
) -> ScreenRunOut:
    bars = await load_bars(
        session,
        source_id,
        universe.nifty50(),
        as_of - timedelta(days=lookback_days(strategy)),
        as_of,
    )
    picks = strategy.rank(bars, as_of, params) if not bars.empty else []
    run = ScreenRun(
        strategy_id=strategy.id,
        params=params.model_dump(mode="json"),
        as_of=as_of,
        data_source=source_id,
        picks=[
            ScreenPick(
                rank=i,
                symbol=p.symbol,
                score=p.score,
                price=p.metrics["close"],
                metrics=p.metrics,
                reasons=p.reasons,
            )
            for i, p in enumerate(picks[:top_n], start=1)
        ],
    )
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return _out(run)


async def get_run(session: AsyncSession, run_id: int) -> ScreenRunOut | None:
    run = await session.get(ScreenRun, run_id)
    return None if run is None else _out(run)


async def today(session: AsyncSession, source_id: str) -> TodayOut | None:
    """Each strategy's screen for the latest cached day with default params.

    Reuses the latest stored run (the refresh job makes one) or runs it now.
    """
    as_of = await latest_date(session, source_id)
    if as_of is None:
        return None
    screens = []
    for strategy in registry.strategies().values():
        defaults = strategy.params().model_dump(mode="json")
        run = (
            await session.execute(
                select(ScreenRun)
                .where(
                    ScreenRun.strategy_id == strategy.id,
                    ScreenRun.as_of == as_of,
                    ScreenRun.data_source == source_id,
                    ScreenRun.params == defaults,  # bound as jsonb: exact equality
                )
                .order_by(ScreenRun.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        screens.append(
            _out(run)
            if run is not None
            else await run_screen(session, strategy, strategy.params(), as_of, source_id)
        )
    return TodayOut(as_of=as_of, data_source=source_id, screens=screens)


async def run_default_screens(sessions: async_sessionmaker[AsyncSession], source_id: str) -> None:
    """Every strategy, default params, the latest cached day. The refresh job calls this."""
    async with sessions() as session:
        as_of = await latest_date(session, source_id)
        if as_of is None:
            return
        for strategy in registry.strategies().values():
            await run_screen(session, strategy, strategy.params(), as_of, source_id)
