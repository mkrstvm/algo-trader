from collections.abc import AsyncGenerator, AsyncIterator, Callable

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.core.plugins import DataSource
from algo_trader.main import create_app
from algo_trader.modules.market import universe
from tests.conftest import make_settings
from tests.market.fakes import FakeSource

ALL_SYMBOLS = [*universe.nifty50(), universe.BENCHMARK]

type Factory = Callable[[DataSource], AsyncGenerator[AsyncClient]]


@pytest.fixture
async def market_client(db: AsyncSession, migrated_url: str) -> AsyncIterator[Factory]:
    """Factory: an API client whose refresher uses the given data source."""

    async def make(source: DataSource) -> AsyncGenerator[AsyncClient]:
        app = create_app(make_settings(database_url=migrated_url), data_source=source)
        async with (
            LifespanManager(app),
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
        ):
            yield c

    yield make


def small_fake() -> FakeSource:
    return FakeSource(ALL_SYMBOLS, history_days=10)
