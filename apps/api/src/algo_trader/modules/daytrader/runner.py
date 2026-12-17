"""Run one India Day Trader script at a time, in the background, and store the result.

One run at a time across all skills: they share the trader-in/ files. The script runs with an
argument list (never a shell), `python -I`, a small environment and a timeout.
"""

import asyncio
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.modules.daytrader import workspace
from algo_trader.modules.daytrader.catalogue import Action, Skill
from algo_trader.modules.daytrader.models import DayTraderRun

log = logging.getLogger(__name__)

MAX_OUTPUT = 200_000
CUT_NOTE = "\n[Output cut at 200,000 characters]"


class DayTraderBusy(Exception):
    """A day-trader run is already going."""


class PaperOff(Exception):
    """The workspace config is not on paper: Broker actions are refused."""


def _text(raw: bytes) -> str:
    s = raw.decode("utf-8", errors="replace")
    return s if len(s) <= MAX_OUTPUT else s[:MAX_OUTPUT] + CUT_NOTE


def status_for(exit_code: int) -> str:
    # The pack uses exit 1 for "nothing found" or "still waiting": a normal answer.
    return "done" if exit_code in (0, 1) else "failed"


class DayTraderRunner:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        workspace_dir: Path,
        pack_dir: Path,
        python: str = sys.executable,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.workspace = workspace_dir
        self.pack = pack_dir
        self.python = python
        self._running = False
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._running

    async def mark_interrupted(self) -> None:
        """At startup: a run still marked running was cut off by a restart."""
        async with self.sessionmaker() as session:
            await session.execute(
                update(DayTraderRun)
                .where(DayTraderRun.status == "running")
                .values(
                    status="failed",
                    error="Interrupted by a restart",
                    finished_at=datetime.now(UTC),
                )
            )
            await session.commit()

    async def start(self, skill: Skill, action: Action, inputs: BaseModel) -> int:
        if self._running:  # check and set with no await between: no double start
            raise DayTraderBusy
        self._running = True
        try:
            self.workspace.mkdir(parents=True, exist_ok=True)
            workspace.ensure_config(self.workspace, self.pack)
            if action.paper_guard and not workspace.is_paper(self.workspace):
                raise PaperOff
            args = action.argv(inputs)
            async with self.sessionmaker() as session:
                run = DayTraderRun(
                    skill=skill.id,
                    action=action.id,
                    inputs=inputs.model_dump(mode="json"),
                    status="running",
                )
                session.add(run)
                await session.commit()
                run_id = run.id
        except BaseException:
            self._running = False
            raise
        self._task = asyncio.create_task(self._run(run_id, action, args))
        return run_id

    async def wait(self) -> None:
        if self._task is not None:
            await self._task

    async def _run(self, run_id: int, action: Action, args: list[str]) -> None:
        values: dict[str, object] = {}
        try:
            before = workspace.snapshot(self.workspace)
            proc = await asyncio.create_subprocess_exec(
                self.python,
                "-I",
                str(self.pack / action.script),
                *args,
                cwd=self.workspace,
                env={
                    "PATH": os.defpath,
                    "HOME": str(self.workspace),
                    "LANG": "C.UTF-8",
                    "TZ": "Asia/Kolkata",
                },
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                out, err = await asyncio.wait_for(proc.communicate(), action.timeout_s)
            except TimeoutError:
                proc.kill()
                out, err = await proc.communicate()
                values = {
                    "status": "timeout",
                    "error": f"Stopped after {action.timeout_s} s with no result.",
                }
            else:
                code = proc.returncode if proc.returncode is not None else -1
                values = {"status": status_for(code), "exit_code": code}
            values |= {
                "stdout": _text(out),
                "stderr": _text(err),
                "files_changed": workspace.changed(before, workspace.snapshot(self.workspace)),
            }
        except Exception as e:
            log.exception("day-trader run %s failed to start", run_id)
            values = {"status": "failed", "error": f"Could not run the script: {e}"}
        finally:
            try:
                async with self.sessionmaker() as session:
                    await session.execute(
                        update(DayTraderRun)
                        .where(DayTraderRun.id == run_id)
                        .values(**values, finished_at=datetime.now(UTC))
                    )
                    await session.commit()
            finally:
                self._running = False
