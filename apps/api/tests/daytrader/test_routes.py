"""Day-trader API: skills, runs, state and paper limits, over a fake pack that echoes its argv."""

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.main import create_app
from algo_trader.modules.daytrader.catalogue import SKILLS
from tests.conftest import make_settings

# Prints its arguments as JSON; news with --hours 168 sleeps first (for the busy test).
ECHO = """import json, sys, time
if sys.argv[1:] and sys.argv[-1] == "168":
    time.sleep(1)
print(json.dumps(sys.argv[1:]))
"""
EXAMPLE = {"budget": 50000, "max_loss_per_trade_inr": 500, "paper": True, "product": "MIS"}


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    return tmp_path / "ws"


@pytest.fixture
async def client(
    db: AsyncSession, migrated_url: str, tmp_path: Path, ws: Path
) -> AsyncIterator[AsyncClient]:
    pack = tmp_path / "pack"
    for s in SKILLS:
        for a in s.actions:
            path = pack / a.script
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(ECHO)
    (pack / "india-budget" / "config.example.json").write_text(json.dumps(EXAMPLE))
    settings = make_settings(database_url=migrated_url, daytrader_dir=ws, daytrader_pack_dir=pack)
    app = create_app(settings)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c


async def run_and_wait(c: AsyncClient, body: dict[str, Any]) -> dict[str, Any]:
    r = await c.post("/api/daytrader/runs", json=body)
    assert r.status_code == 202, r.text
    assert r.json()["status"] == "running"
    for _ in range(200):
        run: dict[str, Any] = (await c.get(f"/api/daytrader/runs/{r.json()['id']}")).json()
        if run["status"] != "running":
            return run
        await asyncio.sleep(0.05)
    raise AssertionError("run did not finish")


async def test_skills_list_has_eleven_with_schemas(client: AsyncClient) -> None:
    skills = (await client.get("/api/daytrader/skills")).json()
    assert len(skills) == 11
    scanner = skills[0]
    assert scanner["id"] == "scanner" and scanner["step"] == 1
    assert scanner["purpose"].startswith("Finds stocks")
    assert scanner["last_run"] is None
    daily = next(a for a in scanner["actions"] if a["id"] == "daily")
    assert daily["label"] == "Pre-market scan"
    assert daily["inputs_schema"]["properties"]["show"]["maximum"] == 100
    assert daily["defaults"] == {"show": 25}
    entry_check = skills[2]["actions"][0]
    assert entry_check["defaults"] == {"setup": "orb", "level": None}  # symbol has none
    approve = next(a for a in skills[7]["actions"] if a["id"] == "approve")
    assert approve["defaults"] == {"index": 1}


async def test_run_then_poll_done(client: AsyncClient) -> None:
    run = await run_and_wait(client, {"skill": "scanner", "action": "daily"})
    assert run["status"] == "done", run
    assert json.loads(run["stdout"]) == ["daily", "--show", "25"]
    assert run["action_label"] == "Pre-market scan"
    assert run["inputs"] == {"show": 25}
    listed = (await client.get("/api/daytrader/runs?skill=scanner")).json()
    assert [r["id"] for r in listed] == [run["id"]]
    skills = (await client.get("/api/daytrader/skills")).json()
    assert skills[0]["last_run"]["id"] == run["id"]


async def test_approve_reply_passed_verbatim(client: AsyncClient) -> None:
    run = await run_and_wait(
        client,
        {"skill": "broker", "action": "approve", "inputs": {"index": 1, "reply": "sure"}},
    )
    assert json.loads(run["stdout"]) == ["approve", "--index", "1", "--reply=sure"]


async def test_bad_symbol_is_422(client: AsyncClient) -> None:
    r = await client.post(
        "/api/daytrader/runs",
        json={"skill": "entry", "action": "check", "inputs": {"symbol": "TCS; rm -rf /"}},
    )
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], list)


async def test_unknown_action_is_404(client: AsyncClient) -> None:
    for body in ({"skill": "nope", "action": "x"}, {"skill": "scanner", "action": "nope"}):
        assert (await client.post("/api/daytrader/runs", json=body)).status_code == 404
    assert (await client.get("/api/daytrader/runs/999999")).status_code == 404


async def test_busy_is_409(client: AsyncClient) -> None:
    slow = {"skill": "news", "action": "check", "inputs": {"hours": 168}}
    first = await client.post("/api/daytrader/runs", json=slow)
    assert first.status_code == 202
    second = await client.post("/api/daytrader/runs", json={"skill": "alerts", "action": "clock"})
    assert second.status_code == 409
    assert second.json()["detail"] == "A day-trader run is already going. Wait for it to finish."
    for _ in range(100):
        if (await client.get(f"/api/daytrader/runs/{first.json()['id']}")).json()[
            "status"
        ] != "running":
            break
        await asyncio.sleep(0.05)


async def test_paper_off_is_409_with_message(client: AsyncClient, ws: Path) -> None:
    (ws / "trader-in").mkdir(parents=True)
    (ws / "trader-in" / "config.json").write_text(json.dumps(EXAMPLE | {"paper": False}))
    r = await client.post("/api/daytrader/runs", json={"skill": "broker", "action": "show"})
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Paper trading is off in the workspace config. The app only trades on paper."
    )


async def test_state_and_config_round_trip(client: AsyncClient) -> None:
    state = (await client.get("/api/daytrader/state")).json()
    assert state["workspace_ready"] is False
    assert state["paper"] is False
    assert all(v is None for v in state["files"].values())

    cfg = (await client.get("/api/daytrader/config")).json()
    assert cfg["budget"] == 50000
    cfg["budget"] = 75000
    cfg["product"] = "CNC"
    r = await client.put("/api/daytrader/config", json=cfg)
    assert r.status_code == 200, r.text
    assert (await client.get("/api/daytrader/config")).json()["budget"] == 75000

    state = (await client.get("/api/daytrader/state")).json()
    assert state["paper"] is True and state["workspace_ready"] is True
    assert state["files"]["config"]["data"]["paper"] is True
    assert state["files"]["config"]["data"]["product"] == "CNC"


async def test_put_config_cannot_turn_paper_off(client: AsyncClient) -> None:
    cfg = (await client.get("/api/daytrader/config")).json()
    r = await client.put("/api/daytrader/config", json=cfg | {"paper": False})
    assert r.status_code == 422


async def test_config_rejects_bad_times(client: AsyncClient) -> None:
    cfg = (await client.get("/api/daytrader/config")).json()
    r = await client.put("/api/daytrader/config", json=cfg | {"no_entries_after": "25:00"})
    assert r.status_code == 422
