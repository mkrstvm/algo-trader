"""Backtest API: start one, list them, read one (status, summary, periods)."""

from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from algo_trader.core import registry
from algo_trader.modules.backtest.models import BacktestRun
from algo_trader.modules.backtest.service import (
    CAVEATS,
    BacktestBusy,
    BacktestRunner,
    default_start,
    strategy_name,
)
from algo_trader.modules.screener.service import latest_date

router = APIRouter(prefix="/api")

NO_DATA = "No market data yet. Run a refresh first."
Status = Literal["running", "done", "failed"]


class StartRequest(BaseModel):
    strategy_id: str
    params: dict[str, Any] | None = None
    start: date | None = None
    end: date | None = None


class BacktestStarted(BaseModel):
    id: int
    status: Status


class Headline(BaseModel):
    periods: int
    hit_rate: float | None
    avg_excess_return: float | None


class RunListItem(BaseModel):
    id: int
    strategy_id: str
    strategy_name: str
    params: dict[str, Any]
    start: date
    end: date
    status: Status
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    headline: Headline | None


class PeriodOut(BaseModel):
    as_of: date
    exit_date: date | None
    status: Literal["closed", "open", "cash"]
    picks: list[dict[str, Any]]
    pick_return: float | None
    benchmark_return: float | None


class RunOut(RunListItem):
    rebalance: str
    data_source: str
    summary: dict[str, Any] | None
    periods: list[PeriodOut]
    caveats: list[str]


def _runner(request: Request) -> BacktestRunner:
    runner: BacktestRunner = request.app.state.backtests
    return runner


def _item(run: BacktestRun) -> dict[str, Any]:
    s = run.summary
    return {
        "id": run.id,
        "strategy_id": run.strategy_id,
        "strategy_name": strategy_name(run.strategy_id),
        "params": run.params,
        "start": run.start,
        "end": run.end,
        "status": run.status,
        "error": run.error,
        "created_at": run.created_at,
        "finished_at": run.finished_at,
        "headline": None
        if s is None
        else {
            "periods": s["periods"],
            "hit_rate": s["hit_rate"],
            "avg_excess_return": s["avg_excess_return"],
        },
    }


@router.post(
    "/backtests",
    status_code=202,
    response_model=BacktestStarted,
    responses={404: {"description": "Unknown strategy"}, 409: {"description": "Busy or no data"}},
)
async def start_backtest(request: Request, body: StartRequest) -> BacktestStarted:
    try:
        strategy = registry.strategy(body.strategy_id)
    except KeyError:
        raise HTTPException(404, f"Unknown strategy: {body.strategy_id}") from None
    try:
        params = strategy.params.model_validate(body.params or {})
    except ValidationError as e:
        detail = jsonable_encoder(e.errors(include_url=False, include_context=False))
        raise HTTPException(422, detail) from None
    runner = _runner(request)
    async with runner.sessionmaker() as session:
        latest = await latest_date(session, runner.source_id)
    if latest is None:
        raise HTTPException(409, NO_DATA)
    end = min(body.end or latest, latest)
    start = body.start or default_start(strategy.horizon, end)
    if start >= end:
        raise HTTPException(422, "The start date must be before the end date")
    try:
        run_id = await runner.start(strategy, params, start, end)
    except BacktestBusy:
        raise HTTPException(409, "A backtest is already running") from None
    return BacktestStarted(id=run_id, status="running")


@router.get("/backtests", response_model=list[RunListItem])
async def list_backtests(request: Request) -> list[RunListItem]:
    async with _runner(request).sessionmaker() as session:
        runs = (
            (await session.execute(select(BacktestRun).order_by(BacktestRun.id.desc())))
            .scalars()
            .all()
        )
        return [RunListItem.model_validate(_item(r)) for r in runs]


@router.get(
    "/backtests/{run_id}", response_model=RunOut, responses={404: {"description": "No such run"}}
)
async def get_backtest(request: Request, run_id: int) -> RunOut:
    async with _runner(request).sessionmaker() as session:
        run = await session.get(BacktestRun, run_id)
        if run is None:
            raise HTTPException(404, "No such backtest")
        return RunOut.model_validate(
            _item(run)
            | {
                "rebalance": run.rebalance,
                "data_source": run.data_source,
                "summary": run.summary,
                "periods": [
                    {
                        "as_of": p.as_of,
                        "exit_date": p.exit_date,
                        "status": p.status,
                        "picks": p.picks,
                        "pick_return": p.pick_return,
                        "benchmark_return": p.benchmark_return,
                    }
                    for p in run.periods
                ],
                "caveats": CAVEATS,
            }
        )
