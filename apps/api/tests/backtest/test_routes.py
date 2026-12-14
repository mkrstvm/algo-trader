import asyncio
import math
import threading
from datetime import date
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.backtest import service as backtest_service
from tests.api_helpers import client_for, seeded
from tests.conftest import Factory
from tests.market.fakes import nifty_market


async def wait_done(c: AsyncClient, run_id: int) -> dict[str, Any]:
    for _ in range(600):
        body: dict[str, Any] = (await c.get(f"/api/backtests/{run_id}")).json()
        if body["status"] != "running":
            return body
        await asyncio.sleep(0.05)
    raise AssertionError("backtest did not finish")


async def test_backtest_completes_with_summary(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.post("/api/backtests", json={"strategy_id": "pullback_uptrend"})
        assert r.status_code == 202
        run_id = r.json()["id"]
        assert r.json()["status"] == "running"
        body = await wait_done(c, run_id)
    assert body["status"] == "done", body["error"]
    assert body["strategy_id"] == "pullback_uptrend"
    assert body["end"] == "2026-12-11"
    assert body["start"] == "2023-12-11"  # 3 years for the short horizon
    assert len(body["periods"]) == 36
    sm = body["summary"]
    assert sm["periods"] > 0
    assert sm["periods"] + sm["cash_periods"] + sm["open_periods"] == 36
    assert math.isfinite(sm["hit_rate"])
    assert sm["curve"][0]["picks"] == 100
    assert len(body["caveats"]) == 2
    closed = [p for p in body["periods"] if p["status"] == "closed"]
    assert closed[0]["picks"][0]["name"]
    assert closed[0]["exit_date"] is not None


async def test_long_horizon_uses_four_years(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.post("/api/backtests", json={"strategy_id": "quality_discount"})
        body = await wait_done(c, r.json()["id"])
    assert body["status"] == "done", body["error"]
    assert body["start"] == "2022-12-11"
    assert len(body["periods"]) == 48


async def test_second_backtest_while_running_is_409(
    market_client: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()
    real = backtest_service.run_backtest  # type: ignore[attr-defined]

    def slow(*args: Any, **kwargs: Any) -> Any:
        release.wait(timeout=10)
        return real(*args, **kwargs)

    monkeypatch.setattr(backtest_service, "run_backtest", slow)
    async with seeded(market_client) as c:
        first = await c.post("/api/backtests", json={"strategy_id": "pullback_uptrend"})
        second = await c.post("/api/backtests", json={"strategy_id": "quality_discount"})
        assert second.status_code == 409
        assert second.json() == {"detail": "A backtest is already running"}
        release.set()
        assert (await wait_done(c, first.json()["id"]))["status"] == "done"


async def test_bad_window_is_422(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.post(
            "/api/backtests",
            json={"strategy_id": "pullback_uptrend", "start": "2026-06-01", "end": "2026-01-01"},
        )
    assert r.status_code == 422
    assert r.json() == {"detail": "The start date must be before the end date"}


async def test_bad_params_is_422(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.post(
            "/api/backtests",
            json={"strategy_id": "pullback_uptrend", "params": {"rsi_min": 70, "rsi_max": 50}},
        )
    assert r.status_code == 422


async def test_unknown_strategy_is_404(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        r = await c.post("/api/backtests", json={"strategy_id": "nope"})
    assert r.status_code == 404


async def test_no_data_is_409(market_client: Factory) -> None:
    async with client_for(market_client, nifty_market()) as c:
        r = await c.post("/api/backtests", json={"strategy_id": "pullback_uptrend"})
    assert r.status_code == 409
    assert r.json() == {"detail": "No market data yet. Run a refresh first."}


async def test_interrupted_runs_marked_failed_on_startup(
    market_client: Factory, db: AsyncSession
) -> None:
    await db.execute(
        text(
            'INSERT INTO backtest_runs (strategy_id, params, start, "end", status, data_source)'
            " VALUES ('pullback_uptrend', '{}', '2024-01-01', '2025-01-01', 'running', 'fake')"
        )
    )
    await db.commit()
    async with client_for(market_client, nifty_market()) as c:
        [run] = (await c.get("/api/backtests")).json()
    assert run["status"] == "failed"
    detail_error = run["error"]
    assert detail_error == "Interrupted by a restart"


async def test_list_is_newest_first_with_headline(market_client: Factory) -> None:
    async with seeded(market_client) as c:
        a = (await c.post("/api/backtests", json={"strategy_id": "pullback_uptrend"})).json()
        await wait_done(c, a["id"])
        b = (await c.post("/api/backtests", json={"strategy_id": "quality_discount"})).json()
        await wait_done(c, b["id"])
        runs = (await c.get("/api/backtests")).json()
        missing = await c.get("/api/backtests/999999")
    assert [r["id"] for r in runs] == [b["id"], a["id"]]
    assert runs[0]["strategy_name"] == "Quality at a discount"
    assert set(runs[1]["headline"]) == {"periods", "hit_rate", "avg_excess_return"}
    assert missing.status_code == 404


def test_default_window_years() -> None:
    assert backtest_service.default_start("short", date(2026, 12, 11)) == date(2023, 12, 11)
    assert backtest_service.default_start("long", date(2026, 12, 11)) == date(2022, 12, 11)
