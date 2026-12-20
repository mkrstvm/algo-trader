"""Fixtures for practice trading: an API client with a fixed clock, and order rows."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.main import create_app
from tests.conftest import make_settings
from tests.market.fakes import Clock, FakeSource

IST = ZoneInfo("Asia/Kolkata")


def ist(d: int, h: int, m: int, s: int = 0) -> datetime:
    """A time in December 2026, in India. 18 Dec is a Friday, 19 Dec a Saturday, 21 Dec a Monday."""
    return datetime(2026, 12, d, h, m, s, tzinfo=IST)


@dataclass
class Recorded:
    fetches: list[list[str]] = field(default_factory=list)
    histories: list[list[str]] = field(default_factory=list)


@dataclass
class Api:
    app: FastAPI
    client: AsyncClient
    clock: Clock
    recorded: Recorded


@pytest.fixture
async def api(db: AsyncSession, migrated_url: str) -> AsyncIterator[Api]:
    clock = Clock(ist(18, 11, 0))
    app = create_app(
        make_settings(database_url=migrated_url), data_source=FakeSource([]), clock=clock
    )
    recorded = Recorded()
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        app.state.prices.fetch_soon = recorded.fetches.append
        app.state.refresher.load_history = recorded.histories.append
        yield Api(app, c, clock, recorded)
