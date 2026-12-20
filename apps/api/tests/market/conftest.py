from collections.abc import AsyncIterator
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.main import create_app
from algo_trader.modules.market import universe
from tests.conftest import Factory, make_settings
from tests.market.fakes import FakeSource

__all__ = [
    "ALL_SYMBOLS",
    "IST",
    "NOW",
    "AppClient",
    "Factory",
    "Recorder",
    "record_fetches",
    "record_history",
    "small_fake",
]

ALL_SYMBOLS = [*universe.nifty50(), universe.BENCHMARK]

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 18, 11, 0, tzinfo=IST)  # a Friday, market open

type AppClient = tuple[FastAPI, AsyncClient]


def small_fake() -> FakeSource:
    return FakeSource(ALL_SYMBOLS, history_days=10)


@pytest.fixture
async def app_client(db: AsyncSession, migrated_url: str) -> AsyncIterator[AppClient]:
    """The API at NOW, on a fake source with no bars of its own."""
    app = create_app(
        make_settings(database_url=migrated_url), data_source=FakeSource([]), clock=lambda: NOW
    )
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield app, c


class Recorder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, symbols: list[str]) -> None:
        self.calls.append(list(symbols))


def record_fetches(app: FastAPI) -> Recorder:
    """Record the prices job's on-demand fetches instead of running them."""
    rec = Recorder()
    app.state.prices.fetch_soon = rec
    return rec


def record_history(app: FastAPI) -> Recorder:
    """Record the refresher's history loads instead of running them."""
    rec = Recorder()
    app.state.refresher.load_history = rec
    return rec
