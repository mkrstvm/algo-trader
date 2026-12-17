"""FastAPI app factory."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from algo_trader.config import Settings, get_settings
from algo_trader.core import registry
from algo_trader.core.plugins import DataSource
from algo_trader.db import CONNECT_TIMEOUT_S, get_engine, make_engine
from algo_trader.modules.backtest.routes import router as backtest_router
from algo_trader.modules.backtest.service import BacktestRunner
from algo_trader.modules.daytrader.routes import router as daytrader_router
from algo_trader.modules.daytrader.runner import DayTraderRunner
from algo_trader.modules.market.jobs import MarketRefresher, make_scheduler
from algo_trader.modules.market.routes import router as market_router
from algo_trader.modules.screener.routes import router as screener_router
from algo_trader.modules.screener.service import run_default_screens

log = logging.getLogger(__name__)


class Health(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "unreachable"]


def create_app(
    settings: Settings | None = None, *, data_source: DataSource | None = None
) -> FastAPI:
    settings = settings or get_settings()
    source = data_source or registry.data_source(registry.DEFAULT_DATA_SOURCE)
    docs = settings.env != "prod"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = make_engine(str(settings.database_url))
        app.state.sessionmaker = async_sessionmaker(app.state.engine, expire_on_commit=False)
        app.state.refresher = MarketRefresher(
            app.state.sessionmaker, source, after_refresh=run_default_screens
        )
        app.state.backtests = BacktestRunner(app.state.sessionmaker, source.id)
        app.state.daytrader = DayTraderRunner(
            app.state.sessionmaker,
            settings.daytrader_dir.resolve(),
            settings.daytrader_pack_dir.resolve(),
        )
        # Side by side, so a database that never answers costs one connect timeout, not two.
        results = await asyncio.gather(
            app.state.backtests.mark_interrupted(),
            app.state.daytrader.mark_interrupted(),
            return_exceptions=True,
        )
        for what, result in zip(("backtests", "day-trader runs"), results, strict=True):
            if isinstance(result, OSError | SQLAlchemyError):
                log.warning("startup: could not check for interrupted %s", what)
            elif isinstance(result, BaseException):
                raise result
        scheduler = make_scheduler(app.state.refresher) if settings.scheduler_enabled else None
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
    app.include_router(market_router)
    app.include_router(screener_router)
    app.include_router(backtest_router)
    app.include_router(daytrader_router)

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
