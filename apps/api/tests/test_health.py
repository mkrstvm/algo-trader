import asyncio
import time

from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from algo_trader.main import create_app
from tests.conftest import make_settings


async def test_health_ok(client: AsyncClient) -> None:
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


async def test_health_reports_unreachable_database() -> None:
    app = create_app(make_settings(database_url="postgresql+asyncpg://x:x@127.0.0.1:1/x"))
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c,
    ):
        started = time.monotonic()
        r = await c.get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"status": "error", "database": "unreachable"}
    assert time.monotonic() - started < 5


async def test_unknown_route_is_404(client: AsyncClient) -> None:
    assert (await client.get("/api/nope")).status_code == 404


async def test_health_times_out_when_database_never_answers() -> None:
    """A database that accepts the connection but never replies must not hang /api/health."""

    async def silent(_r: asyncio.StreamReader, _w: asyncio.StreamWriter) -> None:
        await asyncio.sleep(3600)

    server = await asyncio.start_server(silent, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    app = create_app(make_settings(database_url=f"postgresql+asyncpg://x:x@127.0.0.1:{port}/x"))
    try:
        async with (
            LifespanManager(app),
            AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c,
        ):
            started = time.monotonic()
            r = await c.get("/api/health")
            elapsed = time.monotonic() - started
    finally:
        server.close()
    assert r.status_code == 503
    assert r.json() == {"status": "error", "database": "unreachable"}
    assert 2.5 < elapsed < 4.5
