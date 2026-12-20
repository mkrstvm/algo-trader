"""Market data API: refresh now, cache status, and the plugin list."""

from datetime import date, datetime, timedelta
from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from algo_trader.core import indicators as ind
from algo_trader.core import registry
from algo_trader.modules.market import universe
from algo_trader.modules.market.jobs import MarketRefresher, RefreshBusy
from algo_trader.modules.market.quotes import PricesJob
from algo_trader.modules.market.service import coverage, load_bars

router = APIRouter(prefix="/api")


class RefreshStarted(BaseModel):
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


class PricesJobOut(BaseModel):
    last_run_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    symbols: int  # stocks saved by the last successful run
    retry_at: datetime | None  # backing off after a failure until then


class MarketStatus(BaseModel):
    source: str
    running: bool
    last: RefreshStatusOut | None
    symbols: list[SymbolOut]
    prices: PricesJobOut


class BarOut(BaseModel):
    date: date
    close: float
    adj_close: float
    sma50: float | None
    sma200: float | None


class BarsOut(BaseModel):
    symbol: str
    name: str
    bars: list[BarOut]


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
    response_model=RefreshStarted,
    responses={409: {"description": "A refresh is already running"}},
)
async def refresh_now(request: Request) -> RefreshStarted:
    try:
        _refresher(request).start()
    except RefreshBusy:
        raise HTTPException(409, "A refresh is already running") from None
    return RefreshStarted()


@router.get("/market/status", response_model=MarketStatus)
async def market_status(request: Request) -> MarketStatus:
    refresher = _refresher(request)
    async with refresher.sessionmaker() as session:
        rows = await coverage(session, refresher.source.id)
    names = universe.names()
    last = refresher.last
    prices: PricesJob = request.app.state.prices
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
        prices=PricesJobOut(
            last_run_at=prices.last_run_at,
            last_success_at=prices.last_success_at,
            last_error=prices.last_error,
            symbols=prices.last_count,
            retry_at=prices.retry_at,
        ),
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


# Calendar days before the window, so the 200-day average is ready on the window's first day.
SMA_WARMUP_DAYS = 300


@router.get(
    "/market/bars/{symbol}",
    response_model=BarsOut,
    responses={404: {"description": "Symbol not in the cache"}},
)
async def market_bars(
    request: Request, symbol: str, days: int = Query(365, ge=30, le=3650)
) -> BarsOut:
    """Daily bars for a chart: close, adjusted close, and 50/200-day averages (adjusted)."""
    refresher = _refresher(request)
    async with refresher.sessionmaker() as session:
        bars = await load_bars(
            session,
            refresher.source.id,
            [symbol],
            date.today() - timedelta(days=days + SMA_WARMUP_DAYS + 30),
            date.max,
        )
    if bars.empty:
        raise HTTPException(404, f"No bars for {symbol}")
    px = bars["adj_close"]
    bars = bars.assign(sma50=ind.sma(px, 50), sma200=ind.sma(px, 200))
    last: date = bars["date"].iloc[-1]
    window = bars[bars["date"] > last - timedelta(days=days)]

    def opt(v: float) -> float | None:
        return None if pd.isna(v) else float(v)

    return BarsOut(
        symbol=symbol,
        name=universe.names().get(symbol, symbol),
        bars=[
            BarOut(
                date=r["date"],
                close=float(r["close"]),
                adj_close=float(r["adj_close"]),
                sma50=opt(r["sma50"]),
                sma200=opt(r["sma200"]),
            )
            for r in window.to_dict("records")
        ],
    )
