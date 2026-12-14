"""Helpers for API tests: a client for a data source, and one with the cache seeded."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from httpx import AsyncClient

from algo_trader.core.plugins import DataSource
from tests.conftest import Factory
from tests.market.fakes import nifty_market


@asynccontextmanager
async def client_for(factory: Factory, source: DataSource) -> AsyncIterator[AsyncClient]:
    gen = factory(source)
    c = await anext(gen)
    try:
        yield c
    finally:
        await gen.aclose()


@asynccontextmanager
async def seeded(factory: Factory) -> AsyncIterator[AsyncClient]:
    """A client whose cache holds the seeded random market (refreshed, screens run)."""
    async with client_for(factory, nifty_market()) as c:
        assert (await c.post("/api/market/refresh")).status_code == 202
        for _ in range(400):
            status = (await c.get("/api/market/status")).json()
            if not status["running"]:
                break
            await asyncio.sleep(0.05)
        assert status["last"]["error"] is None, status["last"]
        yield c
