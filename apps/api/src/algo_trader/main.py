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
from algo_trader.db import CONNECT_TIMEOUT_S, get_engine, make_engine

log = logging.getLogger(__name__)


class Health(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "unreachable"]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    docs = settings.env != "prod"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = make_engine(str(settings.database_url))
        app.state.sessionmaker = async_sessionmaker(app.state.engine, expire_on_commit=False)
        try:
            yield
        finally:
            await app.state.engine.dispose()

    app = FastAPI(
        title="Algo Trader API",
        lifespan=lifespan,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    app.state.settings = settings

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
