import asyncio
import math
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.core.plugins import DataSource
from algo_trader.modules.screener.models import ScreenRun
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
    """A client whose cache holds the seeded random market (refreshed, screens not run)."""
    async with client_for(factory, nifty_market()) as c:
        assert (await c.post("/api/market/refresh")).status_code == 202
        for _ in range(400):
            status = (await c.get("/api/market/status")).json()
            if not status["running"]:
                break
            await asyncio.sleep(0.05)
        assert status["last"]["error"] is None, status["last"]
        yield c


def expected_note(n: int) -> str | None:
    if n >= 5:
        return None
    if n == 0:
        return "No stocks passed the filters."
    return f"Only {n} stock{'s' if n > 1 else ''} passed the filters."


def assert_finite(value: Any) -> None:
    if isinstance(value, float):
        assert math.isfinite(value)
    elif isinstance(value, dict):
        for v in value.values():
            assert_finite(v)
    elif isinstance(value, list):
        for v in value:
            assert_finite(v)


async def test_today_returns_both_lists_with_reasons(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.get("/api/screens/today")
    assert r.status_code == 200
    body = r.json()
    assert body["as_of"] == "2026-12-11"
    assert body["data_source"] == "fake"
    screens = body["screens"]
    assert [s["strategy"]["id"] for s in screens] == ["pullback_uptrend", "quality_discount"]
    assert [s["strategy"]["horizon"] for s in screens] == ["short", "long"]
    for s in screens:
        assert s["as_of"] == "2026-12-11"
        assert len(s["picks"]) <= 5
        assert [p["rank"] for p in s["picks"]] == list(range(1, len(s["picks"]) + 1))
        assert s["note"] == expected_note(len(s["picks"]))
        for p in s["picks"]:
            assert p["reasons"], p
            assert p["price"] > 0
            assert p["name"]
            assert 0 <= p["score"] <= 100
        scores = [p["score"] for p in s["picks"]]
        assert scores == sorted(scores, reverse=True)
    assert sum(len(s["picks"]) for s in screens) > 0
    assert_finite(body)


async def test_today_reuses_stored_run(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        first = (await c.get("/api/screens/today")).json()
        second = (await c.get("/api/screens/today")).json()
    assert [s["run_id"] for s in first["screens"]] == [s["run_id"] for s in second["screens"]]


async def test_today_without_data_is_409(market_client: Factory) -> None:
    async with client_for(market_client, nifty_market()) as c:
        r = await c.get("/api/screens/today")
    assert r.status_code == 409
    assert r.json() == {"detail": "No market data yet. Run a refresh first."}


async def test_run_with_custom_params(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.post(
            "/api/screens/run",
            json={"strategy_id": "quality_discount", "params": {"min_cagr_pct": 20}},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["params"]["min_cagr_pct"] == 20
        assert all(p["metrics"]["cagr_pct"] >= 20 for p in body["picks"])
        # A custom run doesn't replace today's default-params screen.
        today = (await c.get("/api/screens/today")).json()
    assert body["run_id"] not in [s["run_id"] for s in today["screens"]]


async def test_fewer_than_five_says_so(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        none = await c.post(
            "/api/screens/run",
            json={"strategy_id": "pullback_uptrend", "params": {"rsi_min": 99.9, "rsi_max": 100}},
        )
        few = await c.post(
            "/api/screens/run",
            json={"strategy_id": "quality_discount", "params": {"min_cagr_pct": 25}},
        )
    assert none.json()["picks"] == []
    assert none.json()["note"] == "No stocks passed the filters."
    n = len(few.json()["picks"])
    assert 0 < n < 5, "pick stricter or looser params so this case is exercised"
    assert few.json()["note"] == expected_note(n)


async def test_run_with_bad_params_is_422(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.post(
            "/api/screens/run",
            json={"strategy_id": "pullback_uptrend", "params": {"rsi_min": 60, "rsi_max": 50}},
        )
    assert r.status_code == 422


async def test_unknown_strategy_is_404(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.post("/api/screens/run", json={"strategy_id": "nope"})
    assert r.status_code == 404
    assert r.json() == {"detail": "Unknown strategy: nope"}


async def test_get_run_by_id(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        today = (await c.get("/api/screens/today")).json()
        run = today["screens"][0]
        got = await c.get(f"/api/screens/runs/{run['run_id']}")
        missing = await c.get("/api/screens/runs/999999")
    assert got.json() == run
    assert missing.status_code == 404


async def test_strategies_lists_params_schema(client: AsyncClient) -> None:
    r = await client.get("/api/strategies")
    assert r.status_code == 200
    [short, long] = r.json()
    assert short["id"] == "pullback_uptrend"
    assert short["hold_days"] == 20
    assert short["defaults"]["rsi_max"] == 50
    assert short["params_schema"]["properties"]["rsi_max"]["title"] == "RSI at most"
    assert long["id"] == "quality_discount"
    assert long["summary"].endswith("not buys.")


async def test_refresh_runs_both_default_screens(market_client: Factory, db: AsyncSession) -> None:
    async with seeded(market_client):
        runs = (await db.execute(select(ScreenRun.strategy_id).order_by(ScreenRun.id))).all()
    assert [r[0] for r in runs] == ["pullback_uptrend", "quality_discount"]
