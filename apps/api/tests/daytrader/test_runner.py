"""The day-trader runner: subprocess runs in a workspace, stored in daytrader_runs."""

import json
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from algo_trader.modules.daytrader import workspace
from algo_trader.modules.daytrader.catalogue import Action, NoInputs, Skill
from algo_trader.modules.daytrader.models import DayTraderRun
from algo_trader.modules.daytrader.runner import DayTraderBusy, DayTraderRunner, PaperOff

EXAMPLE = {"budget": 50000, "max_loss_per_trade_inr": 500, "paper": True, "product": "MIS"}


@pytest.fixture
def pack(tmp_path: Path) -> Path:
    p = tmp_path / "pack"
    (p / "india-budget").mkdir(parents=True)
    (p / "india-budget" / "config.example.json").write_text(json.dumps(EXAMPLE))
    return p


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    w = tmp_path / "ws"
    w.mkdir()
    return w


@pytest.fixture
async def sm(
    db: AsyncSession, migrated_url: str
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(migrated_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def script(pack: Path, name: str, body: str) -> str:
    (pack / name).write_text("import sys, os, json, time, pathlib\n" + body + "\n")
    return name


def make(name: str, timeout_s: int = 20, *, paper_guard: bool = False) -> tuple[Skill, Action]:
    act = Action("go", "Go", "", name, NoInputs, lambda _i: ["a", "b"], timeout_s, paper_guard)
    return Skill("fake", "Fake", "p", "h", None, actions=[act]), act


async def run(
    runner: DayTraderRunner, name: str, timeout_s: int = 20, *, guard: bool = False
) -> DayTraderRun:
    skill, act = make(name, timeout_s, paper_guard=guard)
    run_id = await runner.start(skill, act, NoInputs())
    await runner.wait()
    async with runner.sessionmaker() as session:
        row = await session.get(DayTraderRun, run_id)
    assert row is not None
    return row


async def test_run_stores_output_and_files_changed(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    name = script(
        pack,
        "w.py",
        "pathlib.Path('trader-in/watchlist.json').write_text('{}'); print('hello', sys.argv[1:])",
    )
    row = await run(DayTraderRunner(sm, ws, pack), name)
    assert row.status == "done"
    assert row.exit_code == 0
    assert row.stdout == "hello ['a', 'b']\n"
    assert row.files_changed == ["watchlist.json"]
    assert row.skill == "fake" and row.action == "go"
    assert row.finished_at is not None


async def test_exit_code_one_is_done(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    row = await run(DayTraderRunner(sm, ws, pack), script(pack, "one.py", "sys.exit(1)"))
    assert (row.status, row.exit_code) == ("done", 1)


async def test_failing_script_is_failed_with_stderr(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    name = script(pack, "bad.py", "print('NSE said 403', file=sys.stderr); sys.exit(3)")
    row = await run(DayTraderRunner(sm, ws, pack), name)
    assert (row.status, row.exit_code) == ("failed", 3)
    assert "NSE said 403" in row.stderr


async def test_hanging_script_times_out(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    t0 = time.monotonic()
    row = await run(DayTraderRunner(sm, ws, pack), script(pack, "hang.py", "time.sleep(30)"), 1)
    assert row.status == "timeout"
    assert row.error == "Stopped after 1 s with no result."
    assert time.monotonic() - t0 < 5


async def test_second_run_while_running_is_busy(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    runner = DayTraderRunner(sm, ws, pack)
    skill, act = make(script(pack, "slow.py", "time.sleep(1)"))
    await runner.start(skill, act, NoInputs())
    with pytest.raises(DayTraderBusy):
        await runner.start(skill, act, NoInputs())
    await runner.wait()
    assert not runner.running


async def test_first_run_creates_paper_config(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    await run(DayTraderRunner(sm, ws, pack), script(pack, "ok.py", "pass"))
    cfg = json.loads((ws / "trader-in" / "config.json").read_text())
    assert cfg["paper"] is True
    assert cfg["budget"] == 50000


async def test_broker_refused_when_paper_off(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    (ws / "trader-in").mkdir()
    (ws / "trader-in" / "config.json").write_text(json.dumps(EXAMPLE | {"paper": False}))
    runner = DayTraderRunner(sm, ws, pack)
    skill, act = make(script(pack, "t.py", "pass"), paper_guard=True)
    with pytest.raises(PaperOff):
        await runner.start(skill, act, NoInputs())
    assert not runner.running
    async with sm() as session:
        assert (await session.execute(select(DayTraderRun))).first() is None


async def test_interrupted_run_marked_failed(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    async with sm() as session:
        session.add(DayTraderRun(skill="x", action="y", inputs={}, status="running"))
        await session.commit()
    await DayTraderRunner(sm, ws, pack).mark_interrupted()
    async with sm() as session:
        row = (await session.execute(select(DayTraderRun))).scalar_one()
    assert (row.status, row.error) == ("failed", "Interrupted by a restart")


async def test_long_output_is_capped(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    row = await run(DayTraderRunner(sm, ws, pack), script(pack, "big.py", "print('x' * 300000)"))
    assert row.stdout.endswith("\n[Output cut at 200,000 characters]")
    assert len(row.stdout) < 200_100


async def test_inputs_are_stored(
    sm: async_sessionmaker[AsyncSession], pack: Path, ws: Path
) -> None:
    class In(BaseModel):
        n: int = 3

    act = Action("go", "Go", "", script(pack, "i.py", "pass"), In, lambda i: [str(i.n)])
    run_id = await DayTraderRunner(sm, ws, pack).start(Skill("s", "S", "p", "h", None), act, In())
    async with sm() as session:
        row = await session.get(DayTraderRun, run_id)
    assert row is not None and row.inputs == {"n": 3}


def test_read_state_fresh_workspace_all_none(ws: Path) -> None:
    state = workspace.read_state(ws)
    assert set(state) == set(workspace.STATE_FILES)
    assert all(v is None for v in state.values())


def test_read_state_skips_bad_json(ws: Path) -> None:
    (ws / "trader-in" / "state").mkdir(parents=True)
    (ws / "trader-in" / "plan.json").write_text("{not json")
    (ws / "trader-in" / "state" / "broker.json").write_text('{"orders": []}')
    state = workspace.read_state(ws)
    assert state["plan"] is None
    broker = state["broker"]
    assert broker is not None and broker["data"] == {"orders": []}
    assert broker["updated_at"]


def test_is_paper_only_when_true(ws: Path) -> None:
    assert workspace.is_paper(ws) is False  # no config yet: the runner creates it first
    (ws / "trader-in").mkdir()
    (ws / "trader-in" / "config.json").write_text('{"paper": "yes"}')
    assert workspace.is_paper(ws) is False
    (ws / "trader-in" / "config.json").write_text('{"paper": true}')
    assert workspace.is_paper(ws) is True
