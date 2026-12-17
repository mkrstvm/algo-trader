"""Day-trader API: the skills and their menus, runs, the workspace state, and paper limits."""

import json
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import func, select

from algo_trader.modules.daytrader import catalogue, workspace
from algo_trader.modules.daytrader.catalogue import HHMM, Action, Skill
from algo_trader.modules.daytrader.models import DayTraderRun
from algo_trader.modules.daytrader.runner import DayTraderBusy, DayTraderRunner, PaperOff

router = APIRouter(prefix="/api/daytrader")

BUSY = "A day-trader run is already going. Wait for it to finish."
PAPER_OFF = "Paper trading is off in the workspace config. The app only trades on paper."
Status = Literal["running", "done", "failed", "timeout"]
# The pack's own defaults (india-budget/config.example.json), for fields a config leaves out.
DEFAULT_LIMITS: dict[str, Any] = {
    "budget": 50000,
    "max_loss_per_trade_inr": 500,
    "max_daily_loss_inr": 1500,
    "max_trades_per_day": 3,
    "no_entries_before": "09:30",
    "no_entries_after": "14:45",
    "product": "MIS",
}


class DayTraderRunSummary(BaseModel):
    id: int
    skill: str
    action: str
    action_label: str
    status: Status
    exit_code: int | None
    started_at: datetime
    finished_at: datetime | None


class DayTraderRunOut(DayTraderRunSummary):
    inputs: dict[str, Any]
    stdout: str
    stderr: str
    files_changed: list[str]
    error: str | None


class DayTraderActionOut(BaseModel):
    id: str
    label: str
    help: str
    inputs_schema: dict[str, Any]
    defaults: dict[str, Any]


class DayTraderSkillOut(BaseModel):
    id: str
    name: str
    purpose: str
    how_to: str
    step: int | None
    reads: list[str]
    writes: list[str]
    actions: list[DayTraderActionOut]
    last_run: DayTraderRunSummary | None


class DayTraderRunRequest(BaseModel):
    skill: str
    action: str
    inputs: dict[str, Any] = Field(default_factory=dict)


class DayTraderRunStarted(BaseModel):
    id: int
    status: Status


class DayTraderStateFile(BaseModel):
    updated_at: datetime
    data: Any


class DayTraderStateOut(BaseModel):
    paper: bool
    workspace_ready: bool
    files: dict[str, DayTraderStateFile | None]


class DayTraderLimits(BaseModel):
    """The paper limits the owner may change. Paper itself is not a field: it is always on."""

    model_config = ConfigDict(extra="forbid")

    budget: float = Field(ge=1_000, le=10_000_000, title="Paper money (₹)")
    max_loss_per_trade_inr: float = Field(ge=1, le=1_000_000, title="Max loss a trade (₹)")
    max_daily_loss_inr: float = Field(ge=1, le=1_000_000, title="Max loss a day (₹)")
    max_trades_per_day: int = Field(ge=1, le=50, title="Trades a day")
    no_entries_before: HHMM = Field(title="No entries before")
    no_entries_after: HHMM = Field(title="No entries after")
    product: Literal["MIS", "CNC"] = Field(title="Product")

    @field_validator("no_entries_before", "no_entries_after")
    @classmethod
    def _market_hours(cls, v: str) -> str:
        if not "09:15" <= v <= "15:30":
            raise ValueError("Use a time between 09:15 and 15:30.")
        return v


def _runner(request: Request) -> DayTraderRunner:
    runner: DayTraderRunner = request.app.state.daytrader
    return runner


def _label(skill_id: str, action_id: str) -> str:
    try:
        return catalogue.action(skill_id, action_id).label
    except KeyError:
        return action_id


def _summary(run: DayTraderRun) -> DayTraderRunSummary:
    return DayTraderRunSummary(
        id=run.id,
        skill=run.skill,
        action=run.action,
        action_label=_label(run.skill, run.action),
        status=run.status,  # the CHECK constraint keeps it in Status
        exit_code=run.exit_code,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def _defaults(action: Action) -> dict[str, Any]:
    """Each field's default (JSON); a required field has none and is left out."""
    defaults: dict[str, Any] = jsonable_encoder(
        {
            name: f.get_default(call_default_factory=True)
            for name, f in action.inputs.model_fields.items()
            if not f.is_required()
        }
    )
    return defaults


def _skill_out(skill: Skill, last: DayTraderRun | None) -> DayTraderSkillOut:
    return DayTraderSkillOut(
        id=skill.id,
        name=skill.name,
        purpose=skill.purpose,
        how_to=skill.how_to,
        step=skill.step,
        reads=skill.reads,
        writes=skill.writes,
        actions=[
            DayTraderActionOut(
                id=a.id,
                label=a.label,
                help=a.help,
                inputs_schema=a.inputs.model_json_schema(),
                defaults=_defaults(a),
            )
            for a in skill.actions
        ],
        last_run=None if last is None else _summary(last),
    )


@router.get("/skills", response_model=list[DayTraderSkillOut])
async def list_skills(request: Request) -> list[DayTraderSkillOut]:
    async with _runner(request).sessionmaker() as session:
        latest = select(func.max(DayTraderRun.id)).group_by(DayTraderRun.skill).scalar_subquery()
        rows = (
            (await session.execute(select(DayTraderRun).where(DayTraderRun.id.in_(latest))))
            .scalars()
            .all()
        )
    last = {r.skill: r for r in rows}
    return [_skill_out(s, last.get(s.id)) for s in catalogue.SKILLS]


@router.post(
    "/runs",
    status_code=202,
    response_model=DayTraderRunStarted,
    responses={404: {"description": "Unknown skill or action"}, 409: {"description": "Busy"}},
)
async def start_run(request: Request, body: DayTraderRunRequest) -> DayTraderRunStarted:
    try:
        skill = catalogue.skill(body.skill)
        action = catalogue.action(body.skill, body.action)
    except KeyError:
        raise HTTPException(404, f"Unknown action: {body.skill} / {body.action}") from None
    try:
        inputs = action.inputs.model_validate(body.inputs)
    except ValidationError as e:
        detail = jsonable_encoder(e.errors(include_url=False, include_context=False))
        raise HTTPException(422, detail) from None
    try:
        run_id = await _runner(request).start(skill, action, inputs)
    except DayTraderBusy:
        raise HTTPException(409, BUSY) from None
    except PaperOff:
        raise HTTPException(409, PAPER_OFF) from None
    return DayTraderRunStarted(id=run_id, status="running")


@router.get("/runs", response_model=list[DayTraderRunSummary])
async def list_runs(
    request: Request,
    skill: str | None = None,
    limit: int = Query(20, ge=1, le=200),
) -> list[DayTraderRunSummary]:
    query = select(DayTraderRun).order_by(DayTraderRun.id.desc()).limit(limit)
    if skill is not None:
        query = query.where(DayTraderRun.skill == skill)
    async with _runner(request).sessionmaker() as session:
        runs = (await session.execute(query)).scalars().all()
    return [_summary(r) for r in runs]


@router.get(
    "/runs/{run_id}",
    response_model=DayTraderRunOut,
    responses={404: {"description": "No such run"}},
)
async def get_run(request: Request, run_id: int) -> DayTraderRunOut:
    async with _runner(request).sessionmaker() as session:
        run = await session.get(DayTraderRun, run_id)
    if run is None:
        raise HTTPException(404, "No such run")
    return DayTraderRunOut(
        **_summary(run).model_dump(),
        inputs=run.inputs,
        stdout=run.stdout,
        stderr=run.stderr,
        files_changed=run.files_changed,
        error=run.error,
    )


@router.get("/state", response_model=DayTraderStateOut)
async def get_state(request: Request) -> DayTraderStateOut:
    root = _runner(request).workspace
    return DayTraderStateOut(
        paper=workspace.is_paper(root),
        workspace_ready=workspace.read_config(root) is not None,
        files={
            k: None if v is None else DayTraderStateFile.model_validate(v)
            for k, v in workspace.read_state(root).items()
        },
    )


def _current_config(runner: DayTraderRunner) -> dict[str, Any]:
    cfg = workspace.read_config(runner.workspace)
    if cfg is None:  # not created yet: show the pack's defaults without writing anything
        try:
            example = json.loads((runner.pack / workspace.CONFIG_EXAMPLE).read_text())
        except (OSError, ValueError):
            example = {}
        cfg = example if isinstance(example, dict) else {}
    return cfg


def _limits(cfg: dict[str, Any]) -> DayTraderLimits:
    return DayTraderLimits.model_validate(
        {k: cfg.get(k, DEFAULT_LIMITS[k]) for k in DayTraderLimits.model_fields}
    )


@router.get("/config", response_model=DayTraderLimits)
async def get_config(request: Request) -> DayTraderLimits:
    cfg = _current_config(_runner(request))
    return _limits(cfg)


@router.put("/config", response_model=DayTraderLimits, responses={409: {"description": "Busy"}})
async def put_config(request: Request, limits: DayTraderLimits) -> DayTraderLimits:
    runner = _runner(request)
    if runner.running:
        raise HTTPException(409, BUSY)
    cfg = workspace.write_config(runner.workspace, runner.pack, limits.model_dump())
    return _limits(cfg)
