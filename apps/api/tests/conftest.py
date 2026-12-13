"""Shared fixtures: a real Postgres per test session (testcontainers)."""

from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from testcontainers.community.postgres import PostgresContainer

from algo_trader.config import Settings
from algo_trader.main import create_app

# Keep in step with infra/docker-compose.yml.
POSTGRES_IMAGE = "postgres:19-alpine"


def make_settings(**over: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": "postgresql+asyncpg://x:x@127.0.0.1:1/x",
        "env": "test",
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
