"""An API client whose background fetches are recorded instead of run."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import pytest
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.main import create_app
from tests.conftest import make_settings
from tests.market.fakes import FakeSource


@dataclass
class Recorded:
    fetches: list[list[str]] = field(default_factory=list)
    histories: list[list[str]] = field(default_factory=list)


@dataclass
class Api:
    app: FastAPI
    client: AsyncClient
    recorded: Recorded


@pytest.fixture
async def api(db: AsyncSession, migrated_url: str) -> AsyncIterator[Api]:
    app = create_app(make_settings(database_url=migrated_url), data_source=FakeSource([]))
    recorded = Recorded()
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        app.state.prices.fetch_soon = recorded.fetches.append
        app.state.refresher.load_history = recorded.histories.append
        yield Api(app, c, recorded)
