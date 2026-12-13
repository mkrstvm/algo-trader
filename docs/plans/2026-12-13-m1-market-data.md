# M1 Market Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Daily bars for the Nifty 50 and `^NSEI` are cached in Postgres from Yahoo Finance. A refresh fetches only the missing days, runs at 16:30 IST on weekdays, and can be started from the API (spec §9, M1: "Bars for 50 stocks cached; refresh fetches only new days").

**Architecture:** `core/plugins.py` defines the three plugin contracts and `Pick`; `core/registry.py` lists plugin modules explicitly. `plugins/data/yahoo.py` wraps `yfinance.download` behind an injectable downloader, so tests never touch the network. `modules/market/` owns the `daily_bars` table, the universe CSV, the refresh service (incremental, with a dividend/split check), routes, and the scheduler job.

**Tech Stack:** M0 stack plus `yfinance` (Yahoo data), `pandas` (bar frames, spec §5.1), `apscheduler>=3.11,<4` (cron job, spec §3), `pandas-stubs` (dev, mypy strict).

**Spec:** [Phase 0 Design](../specs/phase0_design.md) §5, §5.1, §5.2, §5.3 (`daily_bars`), §9 (M1).

## Global Constraints

- `daily_bars` primary key `(source, symbol, date)`; columns `open, high, low, close, adj_close` are `double precision`, `volume` is `bigint`. Migration `0002_daily_bars`.
- First load fetches **6 years** (`HISTORY_YEARS = 6`, from `today − 6×365 days`); later refreshes fetch only missing dates.
- Universe: `modules/market/universe/nifty50.csv`, from NSE's official list. Columns `symbol,name,industry`, Yahoo symbols (`RELIANCE.NS`, `M&M.NS`), as-of date in the file name's companion constant `NIFTY50_AS_OF = date(2026, 12, 13)`. Benchmark `^NSEI`.
- Refresh job: cron `mon-fri 16:30` in `Asia/Kolkata`. One process only (M0 Dockerfile).
- Tests never call Yahoo. One opt-in live test is marked `network` and skipped unless `ALGO_TRADER_NETWORK_TESTS=1`.
- Branch `m1-market-data`; tag `v1.1` after merge to `main`.

## Review Focus

1. **Yahoo returns nothing for a symbol** (delisted, renamed, a typo, a rate limit): the refresh still stores every other symbol and reports the failed ones. It never fails the whole run. Tested in Task 3 and Task 4.
2. **A dividend or split since the last refresh** changes `adj_close` for all past days. An incremental fetch would leave stale history, which corrupts backtests. The refresh re-fetches from the last stored day; if that day's `adj_close / close` changed, it reloads that symbol's full history. Tested in Task 4.
3. **Refresh on a weekend or holiday, or twice in a day**: nothing new, no error, 0 rows. Tested in Task 4.
4. **Two refreshes at once** (cron + button): the second returns 409 and nothing is written twice. Tested in Task 5.
5. **NaN rows from Yahoo** (half-filled days, all-NaN for failed symbols): dropped, never stored. Tested in Task 3.

## File Structure

| Path | Responsibility |
|---|---|
| `src/algo_trader/core/plugins.py` | `DataSource`, `Strategy`, `Broker` Protocols, `Pick`, `BAR_COLUMNS` |
| `src/algo_trader/core/registry.py` | Explicit plugin list; lookup by id |
| `src/algo_trader/plugins/data/yahoo.py` | `YahooDataSource` |
| `src/algo_trader/plugins/brokers/base.py` | Broker stub note (Protocol lives in core) |
| `src/algo_trader/modules/market/{models,universe,service,routes,jobs}.py`, `universe/nifty50.csv` | Price cache, universe, refresh, API, cron |
| `src/algo_trader/main.py`, `config.py` | Wire router and scheduler; `scheduler_enabled` setting |
| `migrations/versions/0002_daily_bars.py` | Table |
| `tests/core/test_registry.py`, `tests/plugins/test_yahoo.py`, `tests/market/test_{universe,service,routes,jobs}.py` | Tests |

---

### Task 1: Plugin contracts and registry

**Files:** `core/plugins.py`, `core/registry.py`, `plugins/brokers/base.py`, `tests/core/test_registry.py`.

**Interfaces:**
- Produces:
  - `BAR_COLUMNS = ("symbol","date","open","high","low","close","adj_close","volume")`.
  - `class DataSource(Protocol)`: `id: str`, `name: str`, `daily_bars(symbols: list[str], start: date, end: date) -> pd.DataFrame` (columns `BAR_COLUMNS`, `date` as `datetime.date`, `end` **inclusive**, rows with any NaN price dropped).
  - `class Strategy(Protocol)` exactly as spec §5.1 (`id, name, horizon, summary, params, hold_days, min_history_days, rank(bars, as_of, p) -> list[Pick]`).
  - `@dataclass(frozen=True) class Pick: symbol, score, metrics: dict[str, float], reasons: list[str]`.
  - `class Broker(Protocol)`: `id, name, is_real_money: bool`, `place_order(...)`, `orders()`, `positions()`, `holdings()`, `margins()` (signatures typed loosely: `**kwargs: object -> object`; Phase 1 tightens them).
  - `registry.data_sources() -> dict[str, DataSource]`, `registry.data_source(id: str) -> DataSource` (raises `KeyError` with the unknown id), `registry.strategies()` (empty until M2), `registry.brokers()` (empty). `registry.DEFAULT_DATA_SOURCE = "yahoo"`.
  - `registry.build(plugins: Iterable[T]) -> dict[str, T]` raises `ValueError("duplicate plugin id: <id>")`.

- [ ] **Step 1: Failing tests:** `test_build_rejects_duplicate_ids`, `test_data_sources_lists_yahoo` (`"yahoo" in data_sources()` and `data_source("yahoo").name == "Yahoo Finance"`), `test_unknown_data_source_raises_keyerror`.
- [ ] **Step 2:** `uv run pytest tests/core -q` → FAIL (import error).
- [ ] **Step 3:** Implement. `YahooDataSource` can be a bare class with `id`/`name` here; Task 3 fills it in.
- [ ] **Step 4:** `uv run pytest -q && uv run mypy` → pass. Commit `feat(core): plugin contracts and registry`.

### Task 2: `daily_bars` table and universe

**Files:** `modules/market/models.py`, `migrations/versions/0002_daily_bars.py`, `modules/market/universe.py`, `modules/market/universe/nifty50.csv`, `tests/market/test_universe.py`, `tests/test_migrations.py` (head becomes `"0002_daily_bars"`), `tests/conftest.py`.

**Interfaces:**
- Produces: `DailyBar` (SQLAlchemy model on `Base`, table `daily_bars`); `universe.BENCHMARK = "^NSEI"`, `universe.NIFTY50_AS_OF`, `universe.nifty50() -> list[str]` (Yahoo symbols, file order); conftest fixture `db` (an `AsyncSession` on a migrated database; `daily_bars` truncated after each test) and `migrated_url` (session-scoped, upgrade head once).
- `universe/` is a package data dir; CSV path resolved with `importlib.resources`. The Docker image must include it (hatch wheel includes non-py files under the package; verify in Task 6).

- [ ] **Step 1: Failing tests:** `test_nifty50_has_50_unique_ns_symbols` (len 50, unique, all end `.NS`, includes `"RELIANCE.NS"` and `"M&M.NS"`); `test_benchmark_is_nsei`; migrations test expects `"0002_daily_bars"`; `test_daily_bars_primary_key` (insert the same `(source,symbol,date)` twice → `IntegrityError`).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Write the CSV from NSE's `ind_nifty50list.csv` (symbol + `.NS`, company name, industry), the model, and the migration (`op.create_table`, downgrade drops it).
- [ ] **Step 4:** `uv run pytest -q` → pass. Commit `feat(market): daily_bars table and Nifty 50 universe`.

### Task 3: Yahoo data source

**Files:** `plugins/data/yahoo.py`, `tests/plugins/test_yahoo.py`.

**Interfaces:**
- Produces: `YahooDataSource(download: Callable[..., pd.DataFrame] = yfinance.download)`; `id = "yahoo"`, `name = "Yahoo Finance"`. Calls `download(symbols, start=start, end=end + 1 day, auto_adjust=False, actions=False, group_by="ticker", progress=False, threads=True)` and normalizes the `(Ticker, Price)` MultiIndex frame (fields `Open, High, Low, Close, Adj Close, Volume`) to long format `BAR_COLUMNS`, sorted by `(symbol, date)`. Empty input list → empty frame with `BAR_COLUMNS`, without calling `download`.

- [ ] **Step 1: Failing tests** with a fake `download` that returns a hand-built `(Ticker, Price)` frame:
  - `test_normalizes_to_long_format` (2 symbols × 2 days → 4 rows, exact columns, `date` values are `datetime.date`);
  - `test_end_is_inclusive` (fake records the `end` kwarg; `end=date(2026,12,11)` → called with `2026-12-12`);
  - `test_drops_nan_rows_and_failed_symbols` (one symbol all-NaN, one row half-NaN → both absent);
  - `test_empty_symbol_list_does_not_download`;
  - `test_live_download` marked `network`, skipped unless `ALGO_TRADER_NETWORK_TESTS=1`: `RELIANCE.NS`, last 10 days, ≥ 1 row.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** pass + mypy. Commit `feat(plugins): Yahoo Finance data source`.

### Task 4: Refresh service

**Files:** `modules/market/service.py`, `tests/market/test_service.py`.

**Interfaces:**
- Consumes: `DataSource`, `DailyBar`, `universe`.
- Produces:
  - `@dataclass RefreshResult: rows_written: int, symbols_updated: list[str], symbols_reloaded: list[str], symbols_failed: list[str]`.
  - `async def refresh(session: AsyncSession, source: DataSource, symbols: list[str], today: date) -> RefreshResult`.
  - `async def load_bars(session, source_id: str, symbols: list[str], start: date, end: date) -> pd.DataFrame` (`BAR_COLUMNS`, for M2).
  - `async def coverage(session, source_id: str) -> list[SymbolCoverage]` with `symbol, first_date, last_date, rows`.
- Algorithm:
  1. Last stored date per symbol for this source (one `GROUP BY` query).
  2. Symbols with no rows: fetch from `today − 6×365d`. Symbols with a last date `L`: fetch from `L` (inclusive, the overlap day), grouped by `L` so each group is one `daily_bars` call. Skip when `L >= today`.
  3. Overlap check: for each symbol, if the fetched bar for `L` has `adj_close/close` differing from the stored one by more than `1e-6` (relative), delete that symbol's rows and re-fetch from `today − 6×365d` (`symbols_reloaded`).
  4. Insert with `ON CONFLICT (source, symbol, date) DO UPDATE` of every price column (so a revised bar wins).
  5. A requested symbol with no rows in the result and none stored → `symbols_failed`. A symbol with stored rows and no new ones is not a failure.
  6. Blocking `daily_bars` calls run in `asyncio.to_thread`.

- [ ] **Step 1: Failing tests** with a `FakeSource` holding an in-memory bar table and recording each `(symbols, start, end)` call, against the real `db`:
  - `test_first_refresh_loads_six_years` (start passed is `today − 2190 days`; rows stored);
  - `test_second_refresh_fetches_only_from_last_day` (call start = last stored date; only new rows added);
  - `test_refresh_twice_same_day_writes_nothing_new` (`rows_written` counts only new/changed rows: second run 0 is not required; assert row count unchanged and no error);
  - `test_dividend_triggers_full_reload` (change the fake's `adj_close` for all past days; second refresh → symbol in `symbols_reloaded`, stored history matches the new values);
  - `test_failed_symbol_does_not_block_others` (fake has no data for `BAD.NS` → `symbols_failed == ["BAD.NS"]`, others stored);
  - `test_load_bars_returns_range_inclusive`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** pass + ruff + mypy. Commit `feat(market): incremental refresh service`.

### Task 5: API routes and scheduler

**Files:** `modules/market/routes.py`, `modules/market/jobs.py`, `config.py`, `main.py`, `tests/market/test_routes.py`, `tests/market/test_jobs.py`.

**Interfaces:**
- Consumes: `refresh`, `coverage`, `registry`, `universe`.
- Produces:
  - `Settings.scheduler_enabled: bool = True` (tests set `False`).
  - `jobs.MarketRefresher` on `app.state.refresher`: `async run(today: date | None = None) -> RefreshResult` (all of `nifty50() + [BENCHMARK]` with the default source; IST today when `None`); `running: bool`; `last: RefreshStatus | None` (`started_at, finished_at, result | error`). Holds an `asyncio.Lock`; `run` raises `RefreshBusy` when locked.
  - `jobs.make_scheduler(refresher) -> AsyncIOScheduler` with one job `market_refresh`, `CronTrigger(day_of_week="mon-fri", hour=16, minute=30, timezone="Asia/Kolkata")`.
  - `POST /api/market/refresh` → `202 {"status":"started"}` (runs in a background task); `409 {"detail":"A refresh is already running"}` if busy.
  - `GET /api/market/status` → `{"source":"yahoo","running":bool,"last":{...}|null,"symbols":[{symbol,first_date,last_date,rows}]}`.
  - `GET /api/plugins` → `{"data_sources":[{"id","name"}],"strategies":[],"brokers":[]}`.
  - The refresher's data source is injectable: `create_app(settings, data_source=...)` (tests pass a fake).

- [ ] **Step 1: Failing tests:** `test_refresh_starts_and_status_reports_symbols` (POST 202, then poll status until `running` false, `len(symbols) == 51`); `test_second_refresh_while_running_is_409` (fake source blocks on an `asyncio.Event`); `test_plugins_lists_yahoo`; `test_scheduler_job_is_1630_ist_weekdays` (inspect trigger fields and timezone); `test_refresh_records_error` (fake raises → `last.error` set, `running` false, next run allowed).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement; start the scheduler in `lifespan` when enabled, and shut it down on exit. **Step 4:** pass + ruff + mypy. Commit `feat(market): refresh API, status and 16:30 IST job`.

### Task 6: Live check and docs

- [ ] **Step 1:** `docker compose -f infra/docker-compose.yml up -d --build --wait`, then `curl -X POST localhost:8100/api/market/refresh`, poll `/api/market/status` until done. Expected: 51 symbols with `first_date` ≈ 6 years back, and `last_date` = the last trading day.
- [ ] **Step 2:** POST again → status shows `rows_written` small (0 on a weekend) and no reloads.
- [ ] **Step 3:** `ALGO_TRADER_NETWORK_TESTS=1 uv run pytest -m network` → pass.
- [ ] **Step 4:** CLAUDE.md commands: the refresh endpoint. `pre-commit run --all-files` passes. Commit `docs: market data commands`.

**Done when:** all tasks are committed; the live refresh caches 50 stocks + `^NSEI`; the second refresh fetches only from the last stored day; the full suite, ruff, mypy and pre-commit pass. Then merge to `main`, tag `v1.1`, push.
