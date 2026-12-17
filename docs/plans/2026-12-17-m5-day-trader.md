# M5 Day Trader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A **Day trader** tab that runs the 11 India Day Trader skills from the app, paper only: a card and a menu per skill, a form per action, the skill's report as the result, a paper account page, and a saved run history.

**Architecture:** A vendored, pinned copy of the pack's scripts lives in `apps/api/vendor/india_day_trader/`. A new module `modules/daytrader` holds a catalogue (skills → actions → a Pydantic inputs model → an argv builder), a runner that executes `python -I <script> …` as a subprocess in a workspace folder (`<workspace>/trader-in/`) and stores each run in `daytrader_runs`, and a reader for the workspace's JSON files. The web app adds three pages over four new API routes.

**Tech Stack:** M4 stack. No new Python or npm dependencies; the pack is standard-library Python (named in the PR as a vendored dependency, MIT).

**Spec:** [Day Trader Design](../specs/day_trader_design.md) (all sections), [Phase 0 Design](../specs/phase0_design.md) §2, §8.

## Global Constraints

- **Paper only.** No Kite, no `--broker-*` / `--kite-ltp` flags, ever. Broker actions are refused (409 `"Paper trading is off in the workspace config. The app only trades on paper."`) unless `trader-in/config.json` has `"paper": true`. `PUT /api/daytrader/config` always writes `"paper": true`.
- **No free-form command lines.** The browser sends `{skill, action, inputs}`; argv is built from the catalogue. Subprocess with an argument list, never a shell. Symbols match `^[A-Z0-9][A-Z0-9&-]{0,19}$` (upper-cased first). Free text (the approve reply, investor names) is passed as one `--flag=value` token, max 100 characters.
- Workspace: setting `ALGO_TRADER_DAYTRADER_DIR` (default `.daytrader`, relative to the API's working directory); Docker: volume `daytrader` at `/data/daytrader`. Pack: setting `ALGO_TRADER_DAYTRADER_PACK_DIR` (default `vendor/india_day_trader`).
- `trader-in/` and `.daytrader/` in `.gitignore`. The vendored copy has no tests and no fixtures (real data).
- One run at a time across all skills (the skills share `trader-in/` files): a second gets 409 `"A day-trader run is already going. Wait for it to finish."`. This is stricter than the spec's "per skill", and safer.
- Status: exit code 0 or 1 → `done` (the pack uses 1 for "nothing found" / "waiting"); any other code → `failed`; over the timeout → `timeout` (process killed). Default timeout 120 s; scanner `universe` and `daily`/`orb` with index `all` 600 s.
- Stored output capped at 200 000 characters each for stdout and stderr (a note says it was cut).
- Formats and WCAG 2.2 AA as in M4: `₹1,25,000`, `12 Dec 2026`, `4:30 pm`; 44 px targets; report text in a `<pre>` with `whitespace-pre-wrap break-words`, no horizontal scroll at 375 px.
- Copy, verbatim:
  - Badge: `Paper only`
  - Day trader intro: `Eleven skills for day trading NSE stocks, run on paper. Nothing here can place a real order.`
  - NRI note: `If you are an NRI, Zerodha does not allow intraday (MIS) trades. Use these results to learn, not as a plan for a real NRI account.`
  - Data note: `Free, unofficial data (Yahoo, NSE website): it can lag, change or fail. Check anything that matters in Kite.`
- Branch `m5-day-trader`. Commit per task, message ends with the session's co-author line.

## Review Focus

1. **NSE or Yahoo is down or blocks the script:** the run ends `failed` (or `done` with the script's own message) and the page shows stdout and stderr, never a spinner forever. Tested in Task 3 (`test_failing_script_is_failed_with_stderr`).
2. **The API restarts mid-run:** the run is marked `failed` with `"Interrupted by a restart"` at startup, like backtests. Tested in Task 3.
3. **A run hangs** (network stall): killed at its timeout, status `timeout`. Tested in Task 3 with a sleeping fake script and a 1 s timeout.
4. **Approve with a reply that is not a yes** ("sure"): passed verbatim; the pack prints `Not recorded`; the page shows it and records nothing. Tested in Task 4 (`test_approve_reply_passed_verbatim`, using a fake script that echoes argv).
5. **A fresh workspace** (no `trader-in/`): `GET /state` returns every file as `null` and the account page says `No paper trades yet.`; the first run creates `trader-in/config.json` from the pack's example with `"paper": true`. Tested in Tasks 3 and 5.

---

### Task 1: Vendor the pack, settings, Docker

**Files:**
- Create: `apps/api/vendor/india_day_trader/` (copy of `~/tools/india-day-trader-skill` at `7417a8f`: `LICENSE`, `india-*/*.py`, `india-*/SKILL.md`, `india-*/*.example.json`), `apps/api/vendor/india_day_trader/VERSION` (`7417a8f7e7a4…` full SHA, plus the source URL)
- Modify: `apps/api/src/algo_trader/config.py`, `apps/api/Dockerfile` (`COPY vendor ./vendor`), `infra/docker-compose.yml` (volume `daytrader:/data/daytrader`, env `ALGO_TRADER_DAYTRADER_DIR=/data/daytrader`), `apps/api/pyproject.toml` (ruff `extend-exclude = ["vendor"]`; mypy already only checks `src`, `tests`, `migrations`), `.gitignore` (`.daytrader/`)
- Test: `apps/api/tests/daytrader/test_pack.py`

**Interfaces — produces:** `Settings.daytrader_dir: Path = Path(".daytrader")`, `Settings.daytrader_pack_dir: Path = Path("vendor/india_day_trader")`.

- [ ] **Step 1: Failing tests:** `test_pack_is_pinned` (VERSION starts with `7417a8f`); `test_every_script_starts` (parametrised over the 11 scripts: `python -I <script> --help` exits 0 within 20 s, offline); `test_no_fixtures_vendored` (no `tests/` folder, no `.csv`/`.gz`/`.xml` in the vendor tree).
- [ ] **Step 2:** Run `uv run pytest tests/daytrader/test_pack.py` → FAIL. **Step 3:** Copy and wire. **Step 4:** PASS; `uv run ruff check .` clean.
- [ ] **Step 5:** Commit `feat(daytrader): vendor the India Day Trader pack (7417a8f)`.

### Task 2: The catalogue

**Files:** Create `apps/api/src/algo_trader/modules/daytrader/__init__.py`, `catalogue.py`. Test `tests/daytrader/test_catalogue.py`.

**Interfaces — produces:**
```python
Symbol = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True,
                                          pattern=r"^[A-Z0-9][A-Z0-9&-]{0,19}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]

@dataclass(frozen=True)
class Action:
    id: str; label: str; help: str
    script: str                      # relative to the pack, e.g. "india-scanner/scan.py"
    inputs: type[BaseModel]          # extra="forbid"
    argv: Callable[[Any], list[str]] # validated inputs -> arguments after the script path
    timeout_s: int = 120
    paper_guard: bool = False        # Broker actions

@dataclass(frozen=True)
class Skill:
    id: str; name: str; purpose: str; how_to: str
    step: int | None                 # 1..9 in the flow, None for Analyst/Insiders
    reads: list[str]; writes: list[str]   # trader-in file names, for "hands on" text
    actions: list[Action]

SKILLS: list[Skill]
def skill(skill_id: str) -> Skill            # KeyError if unknown
def action(skill_id: str, action_id: str) -> Action   # KeyError if unknown
```

The catalogue (purposes from spec §7.5; `how_to` is two or three plain sentences from each `SKILL.md`):

| step | skill id / name | action id: label → argv |
|---|---|---|
| 1 | `scanner` Scanner | `universe`: Update stock list (`index`: nifty50·nifty500·all) → `universe [--index X]` (none for all; 600 s) · `daily`: Pre-market scan of the stock list (`show` 1–100 = 25) → `daily --show N` (600 s) · `orb`: Opening-range scan (`at` HH:MM optional) → `orb [--at HH:MM]` (600 s) |
| 2 | `news` News | `check`: Check news (`symbols` list[Symbol] 0–20, empty = watchlist and portfolio; `hours` 1–168 = 24) → `[--symbols A B] --hours N` |
| 3 | `entry` Entry | `check`: Check one stock (`symbol`, `setup` orb·level, `level` optional >0) → `check SYMBOL --setup S [--level X] --write` · `watchlist`: Check the watchlist → `watchlist` |
| 4 | `exit` Exit | `plan`: Plan stop and target (`stop` or-mid·or-low·pct:1·atr:1 = or-mid; `target` 1R·1.5R·2R = 2R) → `plan --stop S --target T --write` · `show`: Show plan → `show` |
| 5 | `timemachine` Time Machine | `run`: Run replay (`replays` 1000–20000 = 10000) → `run --replays N --write` (300 s) |
| 6 | `budget` Budget | `size`: Size the trade (`limit` bool = false) → `[--limit] --write` |
| 7 | `risk` Risk | `check`: Check orders → `` (no args) |
| 8 | `broker` Broker (paper) | `show`: Show tickets → `show` · `approve`: Approve (`index` 1–20, `reply` ShortText) → `approve --index N --reply=<reply>` · `decline`: Decline (`index`, `reply` optional) → `decline --index N [--reply=…]` · `flatten`: Close a position (`symbol`, `qty` optional ≥1) → `flatten --symbol S [--qty N]` · `log`: Trade log (`all` bool) → `log [--all]` — all with `paper_guard=True` |
| 9 | `alerts` Alerts | `from_plan`: Add from plan → `add --from-plan` · `price`: Add a price alert (`symbol`, `above`/`below` optional >0, at least one) → `add --symbol S [--above X] [--below Y]` · `check`: Check now → `check` · `list`: List → `list` · `clock`: Market clock → `clock` · `holidays`: Holidays → `holidays` |
| – | `analyst` Analyst | `results`: Analyse a company (`symbol`, `quarters` 2–12 = 5, `standalone` bool) → `SYMBOL --quarters N [--standalone]` |
| – | `insiders` Insiders | `pit`: Insider trades (`symbol` optional, `action` buy·sell·pledge optional) → `pit [SYMBOL] [--action A]` · `deals`: Bulk and block deals (`kind` bulk·block·all = all, `investor` ShortText optional) → `deals --kind K [--investor=…]` · `investors`: Investors I follow → `investors list` · `new`: What is new → `new` |

- [ ] **Step 1: Failing tests:**
  - `test_eleven_skills_in_flow_order` (ids in the table's order; steps 1–9 then None, None);
  - `test_every_action_builds_argv_from_defaults` (each action whose inputs need nothing builds a `list[str]`);
  - `test_symbol_is_upper_cased` (`"reliance"` → argv contains `"RELIANCE"`);
  - `test_bad_symbols_rejected` parametrised over `"RELIANCE; rm -rf /"`, `"../x"`, `"-h"`, `"A"*21` → `ValidationError`;
  - `test_unknown_input_rejected` (`extra="forbid"`);
  - `test_reply_is_one_token` (`approve` with reply `"yes --index 9"` → argv `["approve", "--index", "1", "--reply=yes --index 9"]`);
  - `test_price_alert_needs_a_level`;
  - `test_no_broker_flags_anywhere` (no argv from any action, with any defaults, contains `--broker`, `--kite`).
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS, mypy clean. **Step 5:** Commit `feat(daytrader): skill and action catalogue`.

### Task 3: Runs table and runner

**Files:** Create `modules/daytrader/models.py`, `runner.py`, `workspace.py`; `migrations/versions/0005_daytrader_runs.py`. Modify `main.py` (lifespan: `app.state.daytrader = DayTraderRunner(...)`, `mark_interrupted()`), `tests/conftest.py` (`TABLES += ["daytrader_runs"]`). Test `tests/daytrader/test_runner.py`, `tests/daytrader/fake_pack/` (tiny scripts).

**Interfaces — produces:**
- `DayTraderRun` (`daytrader_runs`): `id BigInteger identity pk, skill String(32), action String(32), inputs JSONB, status String(16) CHECK IN ('running','done','failed','timeout'), exit_code Integer null, stdout Text, stderr Text, files_changed JSONB (list[str]), error Text null, started_at timestamptz default now(), finished_at timestamptz null`; index on `(skill, id)`.
- `workspace.py`: `trader_in(root: Path) -> Path`; `ensure_config(root: Path, pack: Path) -> None` (creates `trader-in/config.json` from `india-budget/config.example.json` with `"paper": true` if missing); `is_paper(root: Path) -> bool` (`True` only if the file parses and `paper is True`); `snapshot(root: Path) -> dict[str, float]` (relative path → mtime, under `trader-in/`); `changed(before, after) -> list[str]` (sorted, new or newer); `read_state(root: Path) -> dict[str, Any | None]` for the names `watchlist, entry, plan, timemachine, orders, risk (state/risk.json), broker (state/broker.json), portfolio, config, alerts` (a file that is missing or not JSON → `None`); `write_config(root: Path, limits: Limits) -> dict[str, Any]` (merge, force `paper: true`).
- `class DayTraderBusy(Exception)`, `class PaperOff(Exception)`.
- `DayTraderRunner(sessionmaker, workspace: Path, pack: Path, python: str = sys.executable)`: `running: bool`; `async mark_interrupted() -> None`; `async start(skill: Skill, action: Action, inputs: BaseModel) -> int` (raises `DayTraderBusy`, `PaperOff`; check-and-set `_running` with no `await` between, as `BacktestRunner`); `async wait() -> None` (test helper: awaits the current task).
- The subprocess: `asyncio.create_subprocess_exec(python, "-I", str(pack / action.script), *argv, cwd=workspace, env={"PATH": os.defpath, "HOME": str(workspace), "LANG": "C.UTF-8", "TZ": "Asia/Kolkata"}, stdout=PIPE, stderr=PIPE)`; `asyncio.wait_for(proc.communicate(), action.timeout_s)`; on timeout `proc.kill()` then `await proc.wait()`.

- [ ] **Step 1: Failing tests** (with a fake pack dir whose scripts are 3-line Python files, and `Action`s built in the test pointing at them):
  - `test_run_stores_output_and_files_changed` (fake writes `trader-in/watchlist.json` and prints `hello`: status `done`, exit 0, stdout `hello\n`, files `["watchlist.json"]`);
  - `test_exit_code_one_is_done`; `test_failing_script_is_failed_with_stderr` (exit 3, stderr kept);
  - `test_hanging_script_times_out` (`time.sleep(30)`, timeout 1 → `timeout`, finished within 5 s);
  - `test_second_run_while_running_is_busy`;
  - `test_first_run_creates_paper_config` (fresh dir → `config.json` with `paper: true` and `budget: 50000`);
  - `test_broker_refused_when_paper_off` (config `paper: false` → `PaperOff`, no row stored);
  - `test_interrupted_run_marked_failed`;
  - `test_read_state_fresh_workspace_all_none`; `test_read_state_skips_bad_json`;
  - `test_long_output_is_capped` (300 000 chars → 200 000 plus the note `[Output cut at 200,000 characters]`).
- [ ] **Step 2:** FAIL. **Step 3:** Implement; write the migration by hand in 0004's style; `uv run alembic upgrade head` against compose Postgres. **Step 4:** PASS (`test_migrations` included). **Step 5:** Commit `feat(daytrader): runs table and subprocess runner`.

### Task 4: API routes and the generated client

**Files:** Create `modules/daytrader/routes.py`; modify `main.py` (include router). Test `tests/daytrader/test_routes.py`. Regenerate `packages/api-client/openapi.json`, `src/schema.ts`; add helpers to `packages/api-client/src/index.ts`.

**Interfaces — produces:**
- `GET /api/daytrader/skills` → `list[SkillOut]`: `{id, name, purpose, how_to, step, reads, writes, actions: [{id, label, help, inputs_schema, defaults}], last_run: RunSummary | null}`; `inputs_schema` is `model_json_schema()`, `defaults` the model's defaults (`{}` when a field is required).
- `POST /api/daytrader/runs` `{skill, action, inputs: dict = {}}` → 202 `{id, status: "running"}`; 404 unknown skill/action; 422 bad inputs (FastAPI-style list); 409 busy or paper off.
- `GET /api/daytrader/runs?skill=&limit=20` → `list[RunSummary]` newest first: `{id, skill, action, action_label, status, exit_code, started_at, finished_at}`.
- `GET /api/daytrader/runs/{id}` → `RunOut` = `RunSummary + {inputs, stdout, stderr, files_changed, error}`; 404.
- `GET /api/daytrader/state` → `{paper: bool, workspace_ready: bool, files: {name: {updated_at, data} | null}}`.
- `GET /api/daytrader/config` → `Limits`; `PUT /api/daytrader/config` `Limits` → `Limits`. `Limits`: `budget` 1000–10 000 000, `max_loss_per_trade_inr` 1–1 000 000, `max_daily_loss_inr` 1–1 000 000, `max_trades_per_day` 1–50, `no_entries_before` / `no_entries_after` `HH:MM` 09:15–15:30, `product` MIS·CNC. Paper is not a field.
- Client: types `DayTraderSkill, DayTraderRunSummary, DayTraderRun, DayTraderState, DayTraderLimits`; `api.getDayTraderSkills, startDayTraderRun, getDayTraderRuns(skill?), getDayTraderRun(id), getDayTraderState, getDayTraderConfig, putDayTraderConfig`.
- Add `"PUT"` to `call()`'s method union.

- [ ] **Step 1: Failing tests** (client built with the fake pack via settings `daytrader_pack_dir`, `daytrader_dir=tmp_path`; the real catalogue's script paths are mapped onto one fake script `echo_argv.py` that prints `json.dumps(sys.argv[1:])` by giving the fake pack the same relative paths):
  - `test_skills_list_has_eleven_with_schemas`;
  - `test_run_then_poll_done` (scanner `daily` → poll → `done`, stdout shows `["daily", "--show", "25"]`);
  - `test_approve_reply_passed_verbatim` (reply `"sure"` → stdout contains `"--reply=sure"`);
  - `test_bad_symbol_is_422`; `test_unknown_action_is_404`; `test_busy_is_409`;
  - `test_paper_off_is_409_with_message`;
  - `test_state_and_config_round_trip` (PUT budget 75000 → GET config 75000; `state.files.config.data.paper is True`);
  - `test_put_config_cannot_turn_paper_off` (body with `"paper": false` → 422 extra forbidden).
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS; `pnpm --filter @algo-trader/api-client generate`; vitest for the client still green. **Step 5:** Commit `feat(daytrader): API and client`.

### Task 5: Web pages

**Files:** Modify `apps/web/src/layout.tsx` (tab `Day trader` → `/daytrader`, grid 5 columns), `router.tsx` (routes `/daytrader`, `/daytrader/account`, `/daytrader/$skillId`, `/daytrader/runs/$runId`), `fixtures.ts`. Create `apps/web/src/daytraderForm.ts` (+ test), `pages/DayTraderPage.tsx`, `pages/DayTraderSkillPage.tsx`, `pages/DayTraderRunPage.tsx`, `pages/DayTraderAccountPage.tsx`, `components/RunReport.tsx` (+ tests for each page).

**Interfaces — produces:**
- `daytraderForm.ts`: `type FormField = {name, title, kind: "text"|"symbol"|"symbols"|"number"|"integer"|"boolean"|"choice", required: boolean, choices?: string[], min?, max?, help?}`; `formFields(schema): FormField[]` (pydantic JSON schema: `enum` or `anyOf` of `enum` → choice; `pattern` of Symbol → symbol; `array` → symbols (comma-separated input); `boolean` → checkbox); `toInputs(fields, values): Record<string, unknown>` (blank optional fields left out; symbols split on commas and spaces; numbers as numbers).
- **Day trader page:** title `Day trader`, badge `Paper only`, the intro, NRI note and data note (Global Constraints), the flow as an ordered list of 9 links (each with a `✓ today` marker when its `writes` file was updated today in IST, from `/state`), a link `Paper account`, and the 11 cards (name, purpose, `Last run 4:16 pm · done` or `Not run yet`).
- **Skill page:** name, purpose, `How to use it` (how_to), `Reads … · Hands on …`, the actions as a radio group (`role="radiogroup"`, each option 44 px, label + help), the chosen action's form and **Run**; after Run, poll `getDayTraderRun` every 1 s until not `running`, then show `RunReport`; below, `Recent runs` (links to the run page). For `broker`/`approve`, the reply field label is `Type your reply (yes to approve)`.
- **RunReport:** status line (`Done`, `Failed`, `Timed out after 2 min`, with the exit code), stdout in `<pre>`, stderr in a collapsed `<details>` titled `Messages` (open when failed), `Files updated: watchlist.json, …`, and `Next: Entry →` when the skill has a next step.
- **Run page:** `RunReport` for a stored run, with its inputs listed.
- **Account page:** `Paper account`; `Cash ₹13,166` from `portfolio.cash`; positions table (symbol, shares, product, cost from `lots`); `Today's trades` from `broker.orders` for today (symbol, side, qty, status, `paper` marker); `Limits` form (`Limits` fields) saving with PUT; `No paper trades yet.` when portfolio is null.

- [ ] **Step 1: Failing tests:**
  - `formFields` maps the schema shapes above (one test per kind), `toInputs` drops blanks and splits symbols;
  - DayTraderPage shows the badge, the NRI note and 11 cards from fixtures;
  - SkillPage: choose `Pre-market scan`, Run → the mocked API's run goes `running` then `done`, the report text appears; a 422 shows its message as an alert;
  - SkillPage broker approve: the reply box label; the typed text is sent unchanged;
  - AccountPage: fresh state → `No paper trades yet.`; with portfolio → `₹13,166` and one position row;
  - Layout: five tabs, `Day trader` among them.
- [ ] **Step 2:** FAIL. **Step 3:** Implement with M4's `Page`, `Section`, `Button`, `Notice`, `QueryState`. **Step 4:** `pnpm lint && pnpm typecheck && pnpm test` green. **Step 5:** Commit `feat(web): day trader pages`.

### Task 6: End to end, docs, real run

**Files:** Modify `apps/web/e2e/smoke.spec.ts`, `CLAUDE.md` (layout, commands, a Day trader rule line), `docs/specs/phase0_design.md` §9 (M5 line).

- [ ] **Step 1:** Playwright: open `/daytrader` at the iPhone viewport (API mocked), open Alerts, choose `Market clock`, Run, see the report; no horizontal scroll. Run `pnpm --filter web e2e` → PASS.
- [ ] **Step 2:** `CLAUDE.md`: layout line for `modules/daytrader` and `vendor/`; commands `curl -s localhost:8100/api/daytrader/skills` and a run example; rule: "Day trader is paper only: no Kite flags, no path to `paper: false` from the app."
- [ ] **Step 3:** Real check: `docker compose -f infra/docker-compose.yml up -d --build --wait`; run Alerts → Market clock and Scanner → Update stock list (Nifty 50) → Pre-market scan from the browser; read the reports.
- [ ] **Step 4:** `uv run pytest`, `uv run ruff check . && uv run ruff format --check .`, `uv run mypy`, `pnpm lint && pnpm typecheck && pnpm test`, `pre-commit run --all-files` all green.
- [ ] **Step 5:** Commit `docs: M5 day trader`.
