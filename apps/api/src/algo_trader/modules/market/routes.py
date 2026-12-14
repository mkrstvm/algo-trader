"""Market data API: refresh now, cache status, and the plugin list."""

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from algo_trader.core import registry
from algo_trader.modules.market import universe
from algo_trader.modules.market.jobs import MarketRefresher, RefreshBusy
from algo_trader.modules.market.service import coverage

router = APIRouter(prefix="/api")


class Started(BaseModel):
    status: Literal["started"] = "started"


class RefreshResultOut(BaseModel):
    rows_written: int
    symbols_updated: list[str]
    symbols_reloaded: list[str]
    symbols_failed: list[str]
    symbols_backfilled: list[str]


class RefreshStatusOut(BaseModel):
    started_at: datetime
    finished_at: datetime | None
    result: RefreshResultOut | None
    error: str | None


class SymbolOut(BaseModel):
    symbol: str
    name: str
    first_date: date
    last_date: date
    rows: int


class MarketStatus(BaseModel):
    source: str
    running: bool
    last: RefreshStatusOut | None
    symbols: list[SymbolOut]


class PluginOut(BaseModel):
    id: str
    name: str


class Plugins(BaseModel):
    data_sources: list[PluginOut]
    strategies: list[PluginOut]
    brokers: list[PluginOut]


def _refresher(request: Request) -> MarketRefresher:
    refresher: MarketRefresher = request.app.state.refresher
    return refresher


@router.post(
    "/market/refresh",
    status_code=202,
    response_model=Started,
    responses={409: {"description": "A refresh is already running"}},
)
async def refresh_now(request: Request) -> Started:
    try:
        _refresher(request).start()
    except RefreshBusy:
        raise HTTPException(409, "A refresh is already running") from None
    return Started()


@router.get("/market/status", response_model=MarketStatus)
async def market_status(request: Request) -> MarketStatus:
    refresher = _refresher(request)
    async with refresher.sessionmaker() as session:
        rows = await coverage(session, refresher.source.id)
    names = universe.names()
    last = refresher.last
    return MarketStatus(
        source=refresher.source.id,
        running=refresher.running,
        last=None
        if last is None
        else RefreshStatusOut(
            started_at=last.started_at,
            finished_at=last.finished_at,
            result=None if last.result is None else RefreshResultOut(**vars(last.result)),
            error=last.error,
        ),
        symbols=[
            SymbolOut(
                symbol=r.symbol,
                name=names.get(r.symbol, r.symbol),
                first_date=r.first_date,
                last_date=r.last_date,
                rows=r.rows,
            )
            for r in rows
        ],
    )


@router.get("/plugins", response_model=Plugins)
async def plugins() -> Plugins:
    def out(plugins: dict[str, object]) -> list[PluginOut]:
        return [PluginOut(id=k, name=str(getattr(p, "name", k))) for k, p in plugins.items()]

    return Plugins(
        data_sources=out(dict(registry.data_sources())),
        strategies=out(dict(registry.strategies())),
        brokers=out(dict(registry.brokers())),
    )
