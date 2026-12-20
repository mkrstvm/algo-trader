"""FastAPI app factory."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Literal

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from algo_trader.config import Settings, get_settings
from algo_trader.core import registry
from algo_trader.core.plugins import DataSource, IntradaySource
from algo_trader.db import CONNECT_TIMEOUT_S, get_engine, make_engine
from algo_trader.modules.daytrader.routes import router as daytrader_router
from algo_trader.modules.daytrader.runner import DayTraderRunner
from algo_trader.modules.market import universe
from algo_trader.modules.market.jobs import MarketRefresher, make_scheduler
from algo_trader.modules.market.quotes import PricesJob, QuoteView, load_quotes, utcnow
from algo_trader.modules.market.routes import router as market_router
from algo_trader.modules.market.stocks import router as stocks_router
from algo_trader.modules.screener.routes import router as screener_router
from algo_trader.modules.screener.service import run_default_screens
from algo_trader.modules.trading.engine import BrokerJob, check_waiting, trading_symbols
from algo_trader.modules.trading.orders import Market
from algo_trader.modules.trading.pricing import market_for
from algo_trader.modules.trading.routes import router as trading_router
from algo_trader.modules.watchlist.routes import router as watchlist_router
from algo_trader.modules.watchlist.service import watched_symbols
from algo_trader.plugins.brokers.paper import PaperBroker

log = logging.getLogger(__name__)


class Health(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "unreachable"]


def create_app(
    settings: Settings | None = None,
    *,
    data_source: DataSource | None = None,
    clock: Callable[[], datetime] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    source = data_source or registry.data_source(registry.DEFAULT_DATA_SOURCE)
    # 1-minute prices come from the same source when it has them (Yahoo does).
    intraday = source if isinstance(source, IntradaySource) else None
    now = clock or utcnow
    docs = settings.env != "prod"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = make_engine(str(settings.database_url))
        sessions = async_sessionmaker(app.state.engine, expire_on_commit=False)
        app.state.sessionmaker = sessions

        # The market module learns which stocks are watched from these, not from the tables.
        async def watched() -> list[str]:
            async with sessions() as session:
                return await watched_symbols(session)

        async def price_symbols() -> list[str]:
            """Held stocks, then stocks in waiting orders, then watched ones."""
            async with sessions() as session:
                held = await trading_symbols(session)
            return list(dict.fromkeys([*held, *await watched()]))

        async def outside_nifty50() -> list[str]:
            nifty50 = set(universe.nifty50())
            return [y for y in map(universe.yahoo, await price_symbols()) if y not in nifty50]

        async def check_orders() -> None:
            async with sessions() as session:
                await check_waiting(session, source.id, now())

        app.state.refresher = MarketRefresher(
            sessions,
            source,
            clock=now,
            after_refresh=run_default_screens,
            extra_symbols=outside_nifty50,
        )
        app.state.prices = PricesJob(
            sessions, intraday, price_symbols, clock=now, after_store=check_orders
        )
        app.state.broker_job = BrokerJob(sessions, source.id, source.id, clock=now)

        async def market_for_broker(session: AsyncSession, symbol: str) -> Market:
            return await market_for(session, symbol, now(), app.state.prices, app.state.refresher)

        async def broker_quotes(session: AsyncSession, symbols: list[str]) -> dict[str, QuoteView]:
            return await load_quotes(session, source.id, symbols)

        app.state.broker = PaperBroker().bind(sessions, market_for_broker, now, broker_quotes)
        app.state.daytrader = DayTraderRunner(
            app.state.sessionmaker,
            settings.daytrader_dir.resolve(),
            settings.daytrader_pack_dir.resolve(),
        )
        try:
            await app.state.daytrader.mark_interrupted()
        except (OSError, SQLAlchemyError):
            log.warning("startup: could not check for interrupted day-trader runs")
        scheduler = (
            make_scheduler(app.state.refresher, app.state.prices, app.state.broker_job.tick)
            if settings.scheduler_enabled
            else None
        )
        if scheduler:
            scheduler.start()
        try:
            yield
        finally:
            if scheduler:
                scheduler.shutdown(wait=False)
            await app.state.engine.dispose()

    app = FastAPI(
        title="Algo Trader API",
        lifespan=lifespan,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    app.state.settings = settings
    app.state.clock = now
    app.include_router(market_router)
    app.include_router(stocks_router)
    app.include_router(screener_router)
    app.include_router(daytrader_router)
    app.include_router(watchlist_router)
    app.include_router(trading_router)

    @app.get("/api/health", response_model=Health, responses={503: {"model": Health}})
    async def health(
        engine: Annotated[AsyncEngine, Depends(get_engine)],
    ) -> Health | JSONResponse:
        try:
            await asyncio.wait_for(_ping(engine), CONNECT_TIMEOUT_S)
        except (OSError, SQLAlchemyError, TimeoutError):
            log.warning("health: database unreachable")
            body = Health(status="error", database="unreachable")
            return JSONResponse(status_code=503, content=body.model_dump())
        return Health(status="ok", database="ok")

    return app


async def _ping(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
