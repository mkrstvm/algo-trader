"""Shared fixtures: a real Postgres per test session (testcontainers)."""

from collections.abc import AsyncGenerator, AsyncIterator, Callable, Iterator
from typing import Any

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from testcontainers.community.postgres import PostgresContainer

from algo_trader.config import Settings
from algo_trader.core.plugins import DataSource
from algo_trader.main import create_app

# Tables emptied after each test that uses `db`.
TABLES = [
    "daily_bars",
    "screen_runs",
    "screen_picks",
    "daytrader_runs",
    "quotes",
    "intraday_bars",
    "watchlist_items",
    "watchlists",
    "savings_entries",
    "holdings",
    "orders",
    "trading_settings",
]

# Keep in step with infra/docker-compose.yml.
POSTGRES_IMAGE = "postgres:19-alpine"


def make_settings(**over: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": "postgresql+asyncpg://x:x@127.0.0.1:1/x",
        "env": "test",
        "scheduler_enabled": False,
    }
    values.update(over)
    return Settings(**values)


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as pg:
        yield pg.get_connection_url()


@pytest.fixture
async def client(pg_url: str) -> AsyncIterator[AsyncClient]:
    app = create_app(make_settings(database_url=pg_url))
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c


@pytest.fixture(scope="session")
def migrated_url(pg_url: str) -> str:
    """pg_url with every migration applied (once per session)."""
    from tests.test_migrations import alembic

    result = alembic(pg_url, "upgrade", "head")
    assert result.returncode == 0, result.stderr
    return pg_url


@pytest.fixture
async def db(migrated_url: str) -> AsyncIterator[AsyncSession]:
    """A session on the migrated database. Market tables are emptied after each test."""
    engine = create_async_engine(migrated_url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {', '.join(TABLES)}"))
    finally:
        await engine.dispose()


type Factory = Callable[[DataSource], AsyncGenerator[AsyncClient]]


@pytest.fixture
async def market_client(db: AsyncSession, migrated_url: str) -> AsyncIterator[Factory]:
    """Factory: an API client on the migrated database whose data source is the one given."""

    async def make(source: DataSource) -> AsyncGenerator[AsyncClient]:
        app = create_app(make_settings(database_url=migrated_url), data_source=source)
        async with (
            LifespanManager(app),
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
        ):
            yield c

    yield make
