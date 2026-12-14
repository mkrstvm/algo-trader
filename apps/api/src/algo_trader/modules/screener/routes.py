"""Screener API: today's picks, run a strategy, a stored run, and the strategy list."""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core import registry
from algo_trader.modules.screener import service
from algo_trader.modules.screener.service import ScreenRunOut, TodayOut

router = APIRouter(prefix="/api")

NO_DATA = "No market data yet. Run a refresh first."


class RunRequest(BaseModel):
    strategy_id: str
    params: dict[str, Any] | None = None
    as_of: date | None = None


class RuleOut(BaseModel):
    step: str
    rule: str  # {param} placeholders: the UI fills them with the form's values


class StrategyOut(BaseModel):
    id: str
    name: str
    horizon: Literal["short", "long"]
    summary: str
    hold_days: int
    min_history_days: int
    params_schema: dict[str, Any]
    defaults: dict[str, Any]
    rules: list[RuleOut]


def _sessions(request: Request) -> async_sessionmaker[AsyncSession]:
    maker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    return maker


def _source_id(request: Request) -> str:
    return str(request.app.state.refresher.source.id)


@router.get("/screens/today", response_model=TodayOut, responses={409: {"description": NO_DATA}})
async def screens_today(request: Request) -> TodayOut:
    async with _sessions(request)() as session:
        out = await service.today(session, _source_id(request))
    if out is None:
        raise HTTPException(409, NO_DATA)
    return out


@router.post(
    "/screens/run",
    response_model=ScreenRunOut,
    responses={404: {"description": "Unknown strategy"}, 409: {"description": NO_DATA}},
)
async def run_screen(request: Request, body: RunRequest) -> ScreenRunOut:
    try:
        strategy = registry.strategy(body.strategy_id)
    except KeyError:
        raise HTTPException(404, f"Unknown strategy: {body.strategy_id}") from None
    try:
        params = strategy.params.model_validate(body.params or {})
    except ValidationError as e:
        detail = jsonable_encoder(e.errors(include_url=False, include_context=False))
        raise HTTPException(422, detail) from None
    source_id = _source_id(request)
    async with _sessions(request)() as session:
        as_of = body.as_of or await service.latest_date(session, source_id)
        if as_of is None:
            raise HTTPException(409, NO_DATA)
        return await service.run_screen(session, strategy, params, as_of, source_id)


@router.get(
    "/screens/runs/{run_id}",
    response_model=ScreenRunOut,
    responses={404: {"description": "No such run"}},
)
async def get_run(request: Request, run_id: int) -> ScreenRunOut:
    async with _sessions(request)() as session:
        out = await service.get_run(session, run_id)
    if out is None:
        raise HTTPException(404, "No such run")
    return out


@router.get("/strategies", response_model=list[StrategyOut])
async def strategies() -> list[StrategyOut]:
    return [
        StrategyOut(
            id=s.id,
            name=s.name,
            horizon=s.horizon,
            summary=s.summary,
            hold_days=s.hold_days,
            min_history_days=s.min_history_days,
            params_schema=s.params.model_json_schema(),
            defaults=s.params().model_dump(mode="json"),
            rules=[RuleOut(step=step, rule=rule) for step, rule in s.rules],
        )
        for s in registry.strategies().values()
    ]
