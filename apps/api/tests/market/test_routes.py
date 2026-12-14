import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from httpx import AsyncClient

from algo_trader.core.plugins import DataSource
from tests.market.conftest import ALL_SYMBOLS, Factory, small_fake
from tests.market.fakes import BlockingSource, FailingSource


async def wait_idle(c: AsyncClient) -> dict[str, Any]:
    for _ in range(200):
        body: dict[str, Any] = (await c.get("/api/market/status")).json()
        if not body["running"] and body["last"] is not None:
            return body
        await asyncio.sleep(0.05)
    raise AssertionError("refresh did not finish")


@asynccontextmanager
async def client_for(factory: Factory, source: DataSource) -> AsyncIterator[AsyncClient]:
    gen = factory(source)
    c = await anext(gen)
    try:
        yield c
    finally:
        await gen.aclose()


async def test_refresh_starts_and_status_reports_symbols(market_client: Factory) -> None:
    async with client_for(market_client, small_fake()) as c:
        r = await c.post("/api/market/refresh")
        assert r.status_code == 202
        assert r.json() == {"status": "started"}
        body = await wait_idle(c)
    assert body["source"] == "fake"
    assert len(body["symbols"]) == len(ALL_SYMBOLS) == 51
    assert body["last"]["error"] is None
    assert body["last"]["result"]["symbols_failed"] == []
    assert body["last"]["result"]["symbols_backfilled"] == []
    first = body["symbols"][0]
    assert set(first) == {"symbol", "name", "first_date", "last_date", "rows"}


async def test_second_refresh_while_running_is_409(market_client: Factory) -> None:
    source = BlockingSource(ALL_SYMBOLS)
    async with client_for(market_client, source) as c:
        assert (await c.post("/api/market/refresh")).status_code == 202
        r = await c.post("/api/market/refresh")
        assert r.status_code == 409
        assert r.json() == {"detail": "A refresh is already running"}
        assert (await c.get("/api/market/status")).json()["running"] is True
        source.release.set()
        await wait_idle(c)


async def test_refresh_records_error(market_client: Factory) -> None:
    async with client_for(market_client, FailingSource(ALL_SYMBOLS, history_days=10)) as c:
        assert (await c.post("/api/market/refresh")).status_code == 202
        body = await wait_idle(c)
        assert "Yahoo is down" in body["last"]["error"]
        assert body["last"]["result"] is None
        assert (await c.post("/api/market/refresh")).status_code == 202
        await wait_idle(c)


async def test_plugins_lists_yahoo(client: AsyncClient) -> None:
    r = await client.get("/api/plugins")
    assert r.status_code == 200
    assert r.json() == {
        "data_sources": [{"id": "yahoo", "name": "Yahoo Finance"}],
        "strategies": [
            {"id": "pullback_uptrend", "name": "Pullback in an uptrend"},
            {"id": "quality_discount", "name": "Quality at a discount"},
        ],
        "brokers": [],
    }
