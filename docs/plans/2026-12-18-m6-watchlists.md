# M6 Watchlists and Prices Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The broker-style layout, a searchable Nifty 500, delayed prices that update while the market is open, watchlists, and a stock page with day-by-day prices. Backtests is removed.

**Architecture:**
- **Market module:** it gains
  - the Nifty 500 list;
  - a 1-minute price feed (`IntradaySource`, Yahoo) and the `quotes` and `intraday_bars` tables;
  - a `PricesJob` on the existing scheduler, and a pure market-session function;
  - routes for stocks, quotes and the session.
- **Watchlist module (new):** owns the watchlists. A provider wired in `main.py` tells the market module which stocks to fetch, so no module reads another module's tables.
- **Web app:** a new shell (a header with the Nifty 50 and the market status, phone tabs, a More menu, a watchlist sidebar on computers), a watchlist panel, an "Add to watchlist" control and a stock page.
- **Removed:** the backtest module and its pages.

**Tech Stack:** M5 stack. No new dependencies: yfinance provides the 1-minute bars, and Recharts draws the charts through `TimeChart`.

**Spec:** [Mock Trading Design](../specs/mock_trading_design.md) §2–§7.4, §7.8–§7.10, §8, §9 (M6) and §10. Also [Phase 0 Design](../specs/phase0_design.md) §5.2.

## Global Constraints

- **Symbols:**
  - New tables, routes and the web app use NSE symbols (`RELIANCE`, `M&M`, `BAJAJ-AUTO`), trimmed and upper-cased, matching `^[A-Z0-9][A-Z0-9&-]{0,19}$`. The index is `^NSEI` everywhere.
  - The universe CSVs and `daily_bars` keep Yahoo symbols (`RELIANCE.NS`). Convert only with `universe.nse()` and `universe.yahoo()`.
  - The client encodes symbols in URLs with `encodeURIComponent` (`M&M` → `M%26M`).
- **Stocks:** the Nifty 500, from `universe/nifty500.csv` (NSE's `ind_nifty500list.csv`, downloaded 18 Dec 2026; every Nifty 50 stock is in it). Only these stocks can be searched, added or quoted. Anything else gets 404 or 422 with `<SYMBOL> isn't in the Nifty 500.`
- **No money moves in M6.** Market data stays as floats in rupees, like `daily_bars`.
- **Session (IST):**
  - **Open:** Monday to Friday, 09:15 to 15:30.
  - **Prices job:** every minute, Monday to Friday, 09:14 to 15:35. At all other times, every 15 minutes (minute % 15 == 0).
  - **Stale:** the market is open and the last successful fetch is more than 3 minutes old.
  - **No trading today:** Monday to Friday between 09:30 and 15:30, there was a successful fetch at or after 09:30 today, and the `^NSEI` quote's bar is not from today.
- **Failed fetches:**
  - A fetch that returns no rows at all counts as a failure, because yfinance hides HTTP 429 as an empty frame.
  - After the 1st, 2nd, 3rd and later failures, the next scheduled try waits 2, 4, 8 and then 15 minutes. A success resets this.
- **Cleanup:** the prices job deletes `intraday_bars` rows older than 7 days, once per IST day.
- **Limits:**
  - 10 watchlists of 50 stocks each.
  - List names are 1 to 40 characters, unique ignoring case. The default list is `My watchlist`.
  - Search returns at most 20 stocks. `GET /api/quotes` takes at most 100 symbols.
  - Day by day: 30 rows by default, at most 250.
- **Browser refresh:** price queries refetch every 5 s while the session is `open`, otherwise every 60 s. The session query refetches every 15 s.
- **Layout:** the computer layout starts at 1024 px wide (`useIsWide()`, `matchMedia("(min-width: 1024px)")`). Below that the phone layout is used.
- **Copy, verbatim:**
  - Badge: `Practice money`.
  - Market status: `Open`, `Closed · opens 9:15 am today` (or `tomorrow`, or a weekday name such as `Monday`), `No trading today`.
  - Price time: `Delayed · as of 11:42 am`, or `Closing price, 17 Dec 2026`, or `No price yet`.
  - Stale banner: `Prices aren't updating. Last update 11:42 am.`
  - Footer: `Experiment, not investment advice. Prices from Yahoo Finance, delayed.`
  - Empty watchlist: `Your watchlist is empty. Search above to add stocks, or add them from Strategies.`
  - Full list: `This list is full (50 stocks). Remove one first, or use another list.`
  - Too many lists: `You can have up to 10 watchlists.`
  - Duplicate list name: `You already have a list called "<name>".`
  - Unknown list: `No such watchlist.`
  - Missing history: `Loading price history…`
- **Formats:**
  - As in M4: `₹1,25,000`, `12 Dec 2026`, `11:42 am`.
  - Prices always show paise (`₹1,284.50`). Index levels have no ₹ (`24,612.30`).
  - Changes carry `+` or `−` and ▲ or ▼, with words for screen readers.
  - Accessible names contain the visible label (WCAG 2.5.3).
  - WCAG 2.2 AA, 44 px targets, no `dangerouslySetInnerHTML`.
- **Tests:** test first, against real Postgres. No network, except the opt-in `-m network` tests. A fixed clock for anything that depends on time.
- **Git:** branch `m6-watchlists`, one commit per task, each message ending with the session's co-author line.

## Plan decisions (rulings on the spec)

1. **`intraday_bars(symbols)`** returns the latest session's bars (yfinance `period="1d"`), rather than taking a day as §7.2 says. Only the latest session is ever needed, and on a holiday it returns the last trading day, which is what the "no trading today" rule needs. If a day is needed later, the parameter is cheap to add.
2. **The previous close is read from the daily cache** whenever a quote is read, not stored in `quotes`. The 16:30 refresh keeps it right. The cost is one extra query per request.
3. **The market module maps symbols** (`universe.nse()` and `universe.yahoo()`), not the data source. The price cache already stores Yahoo symbols. When Kite arrives, the mapping moves into the source plugin.
4. **A new stock's daily history uses the existing `refresh()`**, which loads 10 years instead of the one year in §7.2. Its backfill would extend a 1-year load to 10 years on the next refresh anyway. The cost is a few thousand rows per stock.
5. **Outside the session the job runs every 15 minutes**, as well as fetching once on demand for a stock with no quote. This keeps the last session's prices and new stocks current after hours, at about 100 small Yahoo calls a day.
6. **M6 shows only the tabs that exist:** Watchlist and Strategies, plus the More menu. Portfolio, Orders and Savings arrive with M7. Until then, the computer opens on today's picks instead of Portfolio.

## Review Focus

1. **Yahoo answers with nothing** (a 429 that yfinance hides): this counts as a failure, triggers the back-off, and the banner appears after 3 minutes. Covered by Task 3's `test_empty_fetch_is_a_failure` and `test_backoff_after_failure`.
2. **Symbols with `&` or `-`** (`M&M`, `BAJAJ-AUTO`) passing through URLs and the database. Covered by Task 2's `test_search_finds_m_and_m`, Task 6's `test_stock_with_ampersand` and Task 7's `encodes symbols in paths`.
3. **A stock outside the Nifty 50 with no daily history yet:** its quote has no previous close (the change shows `–`), the stock page says `Loading price history…`, and one background load starts. Covered by Task 6's `test_stock_without_history_starts_loading` and Task 8's `says when history is loading`.
4. **A server clock in UTC** (Docker): "today", the session and the 15-minute cadence are all in IST. Covered by Task 3's `test_should_run_ist` and Task 4's `test_session_uses_ist`.
5. **Deleting the list on screen, or the last list:** the panel falls back to the first list, and `GET` recreates `My watchlist`. Covered by Task 5's `test_delete_last_list_then_get_recreates_default` and Task 9's `falls back to the first list when the shown one is deleted`.

---

### Task 1: Remove Backtests

**Files:**
- Delete: `apps/api/src/algo_trader/modules/backtest/`, `apps/api/tests/backtest/`, `apps/web/src/backtest.ts`, `apps/web/src/pages/Backtest*.tsx`
- Create: `apps/api/migrations/versions/0006_drop_backtests.py`, `apps/api/tests/test_backtests_removed.py`
- Modify: `apps/api/src/algo_trader/main.py`, `modules/__init__.py` (docstring), `core/plugins.py` (the `hold_days` docstring becomes "Trading days a pick is meant to be held."), `apps/api/migrations/env.py`, `tests/conftest.py` (`TABLES`), `tests/test_migrations.py`, `apps/web/src/{router.tsx,layout.tsx,layout.test.tsx,fixtures.ts}`, `apps/web/e2e/smoke.spec.ts`, `packages/api-client/{openapi.json,src/schema.ts,src/index.ts,src/index.test.ts}`

**Interfaces:**
- Produces: migration head `0006_drop_backtests`. Upgrade drops `backtest_periods`, then `backtest_runs`. Downgrade recreates both exactly as `0004_backtests` created them, because the round-trip test runs `downgrade base`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_backtests_removed.py
async def test_backtest_routes_are_gone(client):
    assert (await client.get("/api/backtests")).status_code == 404
    assert (await client.get("/api/backtests/1")).status_code == 404

async def test_backtest_tables_are_dropped(db):
    names = (await db.execute(text("select tablename from pg_tables where schemaname = 'public'"))).scalars().all()
    assert {"backtest_runs", "backtest_periods"}.isdisjoint(names)
```

In `tests/test_migrations.py`, the head assertion becomes `0006_drop_backtests`. In `layout.test.tsx`, the tabs become `["Today", "Strategies", "Day trader", "Plugins"]`.

- [ ] **Step 2: Run them and watch them fail**

Run: `cd apps/api && uv run pytest tests/test_backtests_removed.py tests/test_migrations.py -q`
Expected: FAIL (the routes answer 200 and the tables exist).

- [ ] **Step 3: Delete the module and write the migration**
  - Remove the backtest import, `app.state.backtests` and the router from `main.py`.
  - The startup cleanup now awaits only `daytrader.mark_interrupted()`, inside the same `try`/`except (OSError, SQLAlchemyError)` warning.
  - `env.py` no longer imports the backtest models.
  - Write `0006`, and drop both tables from `TABLES`.

- [ ] **Step 4: Remove the web and client parts**
  - Run `pnpm --filter @algo-trader/api-client generate`.
  - Remove the backtest types and functions, and their tests, from `index.ts`.
  - Delete the pages, `backtest.ts` and the backtest fixtures, the routes, the tab, and the e2e backtest test.

- [ ] **Step 5: Run everything**

Run: `cd apps/api && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy`, then from the root `pnpm lint && pnpm typecheck && pnpm test`.
Expected: all pass. `grep -rli backtest apps/api/src apps/web/src packages/api-client/src` finds nothing. (`apps/api/migrations` keeps `0004` and `0006`.)

- [ ] **Step 6: Commit:** `feat: remove backtests`

### Task 2: Nifty 500 list, symbols and search

**Files:**
- Create: `apps/api/src/algo_trader/modules/market/universe/nifty500.csv`, `modules/market/stocks.py` (the router for the stocks, quotes and session routes), `tests/market/test_search.py`
- Modify: `modules/market/universe/__init__.py`, `main.py` (include the router), `tests/market/test_universe.py`

Build `nifty500.csv` from NSE's `ind_nifty500list.csv`, keeping the file order:
- Columns: `symbol,name,industry`.
- `symbol` is `<Symbol>.NS`.
- Commit only the derived CSV, not the download.

**Interfaces:**
- Produces, in `universe`:

```python
NIFTY500_AS_OF = date(2026, 12, 18)

@dataclass(frozen=True)
class Stock:
    symbol: str      # NSE symbol
    name: str
    industry: str

def nifty500() -> list[str]                    # Yahoo symbols, in file order
def nse(symbol: str) -> str                    # "RELIANCE.NS" → "RELIANCE"; "^NSEI" unchanged
def yahoo(symbol: str) -> str                  # "RELIANCE" → "RELIANCE.NS"; "^NSEI" unchanged
def normalise(symbol: str) -> str              # strip, upper-case
def stocks() -> dict[str, Stock]               # by NSE symbol; cached
def stock(symbol: str) -> Stock | None         # normalises first
def search(query: str, limit: int = 20) -> list[Stock]
```

- Search ranking: the exact symbol first, then symbols starting with the query, then names with a word starting with it, then anything containing it. Within a rank, alphabetical by symbol. An empty or blank query returns `[]`.
- Route: `GET /api/stocks/search?q=` (q at most 40 characters) returns `list[StockHit]`, where `StockHit` has `symbol`, `name` and `industry`.

- [ ] **Step 1: Write the failing tests**

```python
def test_nifty500_has_500_yahoo_symbols():
    syms = universe.nifty500(); assert len(syms) == 500 and all(s.endswith(".NS") for s in syms)
def test_every_nifty50_stock_is_known():
    assert all(universe.stock(universe.nse(s)) for s in universe.nifty50())
def test_nse_and_yahoo_round_trip():
    assert universe.nse("M&M.NS") == "M&M" and universe.yahoo("M&M") == "M&M.NS"
    assert universe.nse("^NSEI") == universe.yahoo("^NSEI") == "^NSEI"
def test_search_ranks_symbol_prefix_first():
    assert universe.search("rel")[0].symbol == "RELIANCE"
def test_search_by_name():
    assert "INFY" in [s.symbol for s in universe.search("infosys")]
def test_search_finds_m_and_m():
    assert universe.search("m&m")[0].symbol == "M&M"
def test_search_limit_and_blank():
    assert len(universe.search("a")) == 20 and universe.search("  ") == []
async def test_search_route(client):
    r = await client.get("/api/stocks/search", params={"q": "tcs"})
    assert r.json()[0] == {"symbol": "TCS", "name": "Tata Consultancy Services Ltd.", "industry": "Information Technology"}
```

- [ ] **Step 2: Run them and watch them fail:** `uv run pytest tests/market/test_search.py tests/market/test_universe.py -q`. Expected: FAIL (no `nifty500`).
- [ ] **Step 3: Write the CSV, the functions and the route.**
- [ ] **Step 4: Run them and watch them pass:** same command. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(market): Nifty 500 list and stock search`

### Task 3: Delayed prices: source, tables and job

**Files:**
- Create: `migrations/versions/0007_prices.py`, `modules/market/quotes.py`, `tests/market/test_quotes.py`
- Modify: `core/plugins.py`, `plugins/data/yahoo.py`, `modules/market/models.py`, `modules/market/jobs.py` (`make_scheduler`), `tests/market/fakes.py` (`FakeIntraday`, `BlockingIntraday`), `tests/plugins/test_yahoo.py`, `tests/conftest.py` (`TABLES` gains `quotes` and `intraday_bars`), `tests/test_migrations.py` (head `0007_prices`)

**Interfaces:**
- Produces:

```python
# core/plugins.py
INTRADAY_COLUMNS = ("symbol", "at", "open", "high", "low", "close", "volume")
@runtime_checkable
class IntradaySource(Protocol):
    id: str
    def intraday_bars(self, symbols: list[str]) -> pd.DataFrame: ...
    # The latest session's 1-minute bars, in source symbols. `at` is the bar's start, a tz-aware UTC
    # Timestamp. Rows without a close are left out, and unknown symbols get no rows.

# modules/market/models.py
class Quote(Base):        # "quotes": symbol String(32) PK (NSE), source String(32), price/open/high/low Double,
                          # volume BigInteger, bar_at and fetched_at DateTime(timezone=True)
class IntradayBar(Base):  # "intraday_bars": PK (source, symbol NSE, at timestamptz), open/high/low/close Double, volume BigInteger

# modules/market/quotes.py
@dataclass(frozen=True)
class QuoteView:
    symbol: str
    price: float | None
    prev_close: float | None
    open: float | None
    high: float | None
    low: float | None
    volume: int | None
    as_of: datetime | None        # bar start (UTC) when kind == "minute"
    close_date: date | None       # when kind == "close"
    kind: Literal["minute", "close", "none"]
    @property
    def change(self) -> float | None: ...       # price − prev_close
    @property
    def change_pct(self) -> float | None: ...   # a fraction: price / prev_close − 1

async def store_bars(session: AsyncSession, source_id: str, bars: pd.DataFrame, fetched_at: datetime) -> list[str]
async def load_quotes(session: AsyncSession, daily_source_id: str, symbols: list[str]) -> dict[str, QuoteView]
async def session_closes(session: AsyncSession, source_id: str, symbol: str) -> list[tuple[datetime, float]]
def should_run(now: datetime) -> bool

class NoPrices(Exception): ...    # "No prices came back from Yahoo."
class PricesJob:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], source: IntradaySource | None,
                 symbols: Callable[[], Awaitable[list[str]]], *, clock: Callable[[], datetime] = utcnow) -> None
    running: bool
    last_run_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    last_count: int
    retry_at: datetime | None
    async def run(self, symbols: list[str] | None = None) -> list[str]
    async def tick(self) -> None
    def fetch_soon(self, symbols: list[str]) -> None
```

- **`store_bars`** takes bars already in NSE symbols. It upserts `intraday_bars`, then upserts each symbol's quote from its latest session:
  - `price` is the last close and `open` is the first bar's open;
  - `high` and `low` are the max and min, and `volume` is the sum;
  - `bar_at` is the last bar's `at`.

  It returns the symbols it stored.
- **`load_quotes`** gives every requested symbol a view:
  - **`minute`**, from `quotes`. `prev_close` is the latest daily raw close dated before the bar's IST date.
  - **`close`**, from the latest daily bar when there is no quote. `prev_close` is the daily close before it.
  - **`none`**, when there is neither.
- **`session_closes`** returns `(at, close)` for the latest stored session of that symbol, oldest first.
- **`PricesJob.run`:**
  1. The symbols are the provider's plus `^NSEI`, with duplicates removed and the provider's order kept, unless symbols are passed in.
  2. It maps them with `universe.yahoo` and calls `intraday_bars` in a thread (`asyncio.to_thread`), then maps the result back with `universe.nse`.
  3. If no rows come back, it raises `NoPrices`.
  4. It calls `store_bars`, and prunes old bars once per IST day.
  5. It records the status and returns the stored symbols.
  - **On failure:** `last_error = f"{type(e).__name__}: {e}"`, and `retry_at` is set by the back-off. The error is re-raised.
  - **With `source is None`:** it returns `[]` and records nothing.
  - **Overlap:** the "already running" check and the flag are set synchronously, as in `MarketRefresher`.
- **`tick`** skips if a run is going, if it's before `retry_at`, or if `should_run` is false. Otherwise it runs and swallows the error, which is already recorded.
- **`fetch_soon`** starts a background `run(symbols)`, unless a run is going or the back-off is in force. It logs failures and never raises.
- **Scheduler:** `make_scheduler(refresher, prices: PricesJob | None = None)` adds the job `prices` when it is given, so `main.py` keeps working until Task 4 passes it: `CronTrigger(minute="*", timezone=IST)` calling `prices.tick`, with `coalesce=True`, `max_instances=1` and `misfire_grace_time=30`.
- **Yahoo:** `YahooDataSource.intraday_bars` calls `self._download(symbols, period="1d", interval="1m", auto_adjust=False, actions=False, group_by="ticker", progress=False, threads=True)`. It handles the frame the same way as the daily bars and converts the index to UTC. The live frame was checked on 18 Dec 2026: the index is tz `Asia/Kolkata`, and an unknown ticker comes back as all-NaN columns.

- [ ] **Step 1: Write the failing tests** (use `FakeIntraday`, which returns frames you set up and records its calls, and a fixed clock)

```python
def test_should_run_ist():
    ist = lambda d, h, m: datetime(2026, 12, d, h, m, tzinfo=IST)
    assert should_run(ist(21, 9, 14)) and should_run(ist(21, 15, 35))            # Monday
    assert not should_run(ist(21, 15, 36)) and should_run(ist(21, 15, 45))
    assert not should_run(ist(19, 10, 0)) and should_run(ist(19, 10, 15))          # Saturday
    assert should_run(datetime(2026, 12, 21, 3, 44, tzinfo=UTC))                   # 09:14 IST
async def test_run_stores_bars_and_quote(db): ...      # price = last close, open = first open, high/low, volume sum, bar_at
async def test_run_adds_nifty_and_maps_symbols(db):    # provider ["M&M"] → source called with ["M&M.NS", "^NSEI"]; quote row "M&M"
async def test_empty_fetch_is_a_failure(db):           # raises NoPrices; last_error == "NoPrices: No prices came back from Yahoo."; last_success_at stays None
async def test_backoff_after_failure(db):              # fails at 10:00 → tick 10:01 makes no call, tick 10:02 does; a 2nd failure → 10:06; success resets
async def test_tick_skips_when_running(db):            # BlockingIntraday: a tick during a run makes no second call
async def test_fetch_soon_runs_in_background(db)
async def test_load_quotes_falls_back_to_daily_close(db)   # kind "close", close_date, prev_close = the close before it
async def test_prev_close_is_last_daily_close_before_session(db)  # daily to 17 Dec, bars 18 Dec → prev_close = 17 Dec close; change = price − prev_close
async def test_no_history_gives_none(db)               # kind "none", price None
async def test_old_intraday_bars_are_pruned(db)        # 8-day-old bars go, 6-day-old bars stay
def test_scheduler_has_prices_job(db)                  # id "prices", minute "*", Asia/Kolkata, max_instances 1
def test_yahoo_intraday_shapes()                       # a made-up MultiIndex frame (tz Asia/Kolkata, one all-NaN ticker) → INTRADAY_COLUMNS, UTC, NaN ticker dropped
@pytest.mark.network
def test_yahoo_intraday_bars_live()                    # RELIANCE.NS and ^NSEI → rows, INTRADAY_COLUMNS, tz UTC
```

- [ ] **Step 2: Run them and watch them fail:** `uv run pytest tests/market/test_quotes.py tests/plugins/test_yahoo.py -q`. Expected: FAIL (import errors).
- [ ] **Step 3: Write the protocol, Yahoo method, models, migration `0007_prices`, `quotes.py` and the scheduler job.**
- [ ] **Step 4: Run them and watch them pass:** the same command, then `uv run pytest -q && uv run mypy`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(market): delayed 1-minute prices and the prices job`

### Task 4: Market session, and the quotes and session routes

**Files:**
- Create: `modules/market/session.py`, `tests/market/test_session.py`, `tests/market/test_live_routes.py`
- Modify: `modules/market/stocks.py`, `modules/market/routes.py` (`MarketStatus.prices`), `main.py`

`create_app` gains `clock: Callable[[], datetime] | None = None`, stored as `app.state.clock`. In the lifespan it builds:
- `app.state.prices = PricesJob(sessionmaker, intraday, symbols=<provider>)`, where `intraday = source if isinstance(source, IntradaySource) else None`. The provider returns `[]` until Task 5.
- the scheduler, with the prices job added.

**Interfaces:**
- Produces:

```python
# session.py
@dataclass(frozen=True)
class Session:
    status: Literal["open", "closed", "no_trading"]
    label: str
    stale: bool
def session_at(now: datetime, *, last_success_at: datetime | None, nifty_bar_at: datetime | None) -> Session

# stocks.py: models
class QuoteOut(BaseModel):   # symbol, name, price, prev_close, change, change_pct, open, high, low, volume,
                             # kind: Literal["minute", "close", "none"], as_of: datetime | None, close_date: date | None
class SessionOut(BaseModel): # status, label, stale: bool, last_update_at: datetime | None, nifty: QuoteOut (name "Nifty 50")
# routes.py
class PricesJobOut(BaseModel):  # last_run_at, last_success_at, last_error, symbols: int, retry_at
```

- **Routes:**
  - `GET /api/quotes?symbols=RELIANCE,TCS` returns `list[QuoteOut]` in the order asked, without duplicates. It takes 1 to 100 symbols and normalises them. An unknown symbol gets 422. Symbols whose quote isn't `minute` are passed to `app.state.prices.fetch_soon(...)`.
  - `GET /api/market/session` returns `SessionOut`. Its time comes from `app.state.clock()`, its last update from `prices.last_success_at`, and its Nifty quote from `load_quotes(["^NSEI"])`.
  - `GET /api/market/status` gains `prices: PricesJobOut`.

- [ ] **Step 1: Write the failing tests** (18 Dec 2026 is a Friday)

```python
def at(d, h, m, s=0): return datetime(2026, 12, d, h, m, s, tzinfo=IST)
def test_open_in_session():
    assert session_at(at(18, 11, 0), last_success_at=at(18, 10, 59), nifty_bar_at=at(18, 10, 58)) == Session("open", "Open", False)
def test_stale_after_three_minutes():   # success at 10:56:59 → stale at 11:00; at 10:57:30 → not stale
def test_closed_labels():               # Fri 16:00 "Closed · opens 9:15 am Monday"; Thu 17 16:00 "… tomorrow";
                                        # Mon 21 08:00 "… today"; Sat 19 10:00 "… Monday"; Fri 09:14 "… today"
def test_no_trading_today():            # Fri 10:00, success 09:31, Nifty bar Thu 15:29 → ("no_trading", "No trading today", False); at 09:29 → "open"
def test_session_uses_ist():            # datetime(2026, 12, 18, 3, 50, tzinfo=UTC) (09:20 IST) → "open"
async def test_quotes_route(...):       # stored bars for RELIANCE and TCS → GET ?symbols=reliance,TCS → two rows in that order, kind "minute", change values
async def test_quotes_rejects_unknown(...):   # 422, detail "NOPE isn't in the Nifty 500."
async def test_quotes_fetch_missing_soon(...):# app.state.prices replaced by a recorder → fetch_soon(["TCS"])
async def test_quotes_limit(...):       # 101 symbols → 422
async def test_session_route(...):      # clock at 18 Dec 11:00 IST → status "open", label "Open", nifty.name "Nifty 50"
async def test_market_status_has_prices_job(...)
```

- [ ] **Step 2: Run them and watch them fail:** `uv run pytest tests/market/test_session.py tests/market/test_live_routes.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement it.**
- [ ] **Step 4: Run them and watch them pass:** the same command, then the full API suite and mypy. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(market): market session, quotes and session routes`

### Task 5: Watchlists API

**Files:**
- Create: `modules/watchlist/{__init__,models,service,routes}.py`, `migrations/versions/0008_watchlists.py`, `tests/watchlist/{__init__,test_service,test_routes}.py`
- Modify: `migrations/env.py` (import the models), `main.py`, `modules/market/jobs.py`, `tests/conftest.py` (`TABLES` gains `watchlist_items` and `watchlists`), `tests/test_migrations.py` (head `0008_watchlists`), `tests/market/test_jobs.py`

**Interfaces:**
- Consumes: `universe.stock`, `universe.normalise`, `universe.yahoo`, `universe.nifty50`, and `PricesJob.fetch_soon` (Task 3).
- Produces:

```python
# models: "watchlists" (id PK, name String(40), created_at timestamptz default now(), unique index on lower(name));
#         "watchlist_items" (id PK, watchlist_id FK ON DELETE CASCADE, symbol String(32), added_at; unique (watchlist_id, symbol))
MAX_LISTS = 10; MAX_ITEMS = 50; DEFAULT_NAME = "My watchlist"
@dataclass(frozen=True)
class WatchlistView:
    id: int
    name: str
    symbols: list[str]            # in the order added
class WatchlistError(Exception):  # .status (404, 409 or 422) and .message (copy from Global Constraints)
async def get_lists(session) -> list[WatchlistView]                 # oldest first; creates DEFAULT_NAME if there are none
async def create_list(session, name: str) -> WatchlistView
async def rename_list(session, list_id: int, name: str) -> WatchlistView
async def delete_list(session, list_id: int) -> None
async def add_stock(session, list_id: int, symbol: str) -> tuple[WatchlistView, bool]  # (the list, newly added?)
async def remove_stock(session, list_id: int, symbol: str) -> WatchlistView
async def watched_symbols(session) -> list[str]                     # every list's NSE symbols, first added first, no duplicates

# market/jobs.py
class MarketRefresher:
    def __init__(..., extra_symbols: Callable[[], Awaitable[list[str]]] | None = None)  # Yahoo symbols added to each refresh
    def load_history(self, symbols: list[str]) -> None  # background refresh() of Yahoo symbols that have no daily bars;
                                                        # skips any already loading; logs errors
```

- **Routes (`/api`):**
  - `GET /watchlists` returns `list[WatchlistOut]`. `WatchlistOut` has `id`, `name` and `items: [{symbol, name}]`.
  - `POST /watchlists {name}` returns 201.
  - `PATCH /watchlists/{id} {name}`.
  - `DELETE /watchlists/{id}` returns 204.
  - `POST /watchlists/{id}/items {symbol}` returns 201 when the stock was added and 200 when it was already there, with `WatchlistOut` in both cases. When it was added, it calls `prices.fetch_soon([symbol])`, plus `refresher.load_history([yahoo(symbol)])` for a stock outside the Nifty 50.
  - `DELETE /watchlists/{id}/items/{symbol}` returns 200 with `WatchlistOut`, and also 200 if the stock wasn't in the list.
  - Names are trimmed. An empty name or one over 40 characters gets 422.
- **Wiring in `main.py`:** `async def watched()` reads `watched_symbols` through the sessionmaker. It is the `PricesJob` provider. `MarketRefresher(extra_symbols=…)` adds the Yahoo symbols of watched stocks that are outside the Nifty 50.

- [ ] **Step 1: Write the failing tests**

```python
async def test_first_get_creates_default_list(client)      # [{"id": 1, "name": "My watchlist", "items": []}]
async def test_create_rename_delete(client)
async def test_name_rules(client)                          # "" → 422; 41 characters → 422; "my WATCHLIST" → 409 'You already have a list called "my WATCHLIST".'
async def test_eleventh_list_is_refused(client)            # 409 "You can have up to 10 watchlists."
async def test_add_normalises_and_is_idempotent(client)    # " reliance " → 201, items[0].symbol "RELIANCE"; again → 200, one item
async def test_add_unknown_symbol(client)                  # 422 "NOPE isn't in the Nifty 500."
async def test_list_full(client)                           # 51st stock → 409 "This list is full (50 stocks). Remove one first, or use another list."
async def test_unknown_list(client)                        # PATCH/DELETE/POST items on 999 → 404 "No such watchlist."
async def test_remove_stock_and_delete_cascades(client)
async def test_delete_last_list_then_get_recreates_default(client)
async def test_watched_symbols_dedupes_in_added_order(db)
async def test_add_starts_quote_and_history_fetch(client)  # recorders: "ABB" → fetch_soon(["ABB"]) and load_history(["ABB.NS"]); "RELIANCE" → no load_history
async def test_refresh_includes_watched_stocks(db)         # MarketRefresher(extra_symbols=…) → the fake source is asked for "ABB.NS"
async def test_load_history_skips_cached_and_runs_once(db)
```

- [ ] **Step 2: Run them and watch them fail:** `uv run pytest tests/watchlist tests/market/test_jobs.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement it.**
- [ ] **Step 4: Run them and watch them pass:** the same command, then the full API suite, Ruff and mypy. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(watchlist): watchlists API, and fetch prices for watched stocks`

### Task 6: Stock API

**Files:**
- Modify: `modules/market/stocks.py`
- Create: `tests/market/test_stock_routes.py`

**Interfaces:**
- Consumes: `load_quotes`, `session_closes` and `load_bars`, plus `MarketRefresher.load_history` and `PricesJob.fetch_soon`.
- Produces:
  - `GET /api/stocks/{symbol}?range=1d|1m|6m|1y` (default `1m`) returns `StockOut`, with fields `symbol`, `name`, `industry`, `quote: QuoteOut`, `week52_low`, `week52_high`, `range`, `points: list[ChartPoint]` and `history_loading: bool`. `ChartPoint` has `t: str` and `close: float`.
    - `1d`: the latest stored session's 1-minute closes, with `t` as an ISO UTC datetime. If none are stored, it calls `fetch_soon([symbol])` and returns no points.
    - `1m`, `6m` and `1y`: daily raw closes for the last 30, 182 and 365 calendar days up to the latest daily bar, with `t` as an ISO date.
    - The 52-week range is `min(low)` and `max(high)` over the last 365 days.
    - With no daily bars: `history_loading: true`, and it calls `refresher.load_history([yahoo(symbol)])`.
    - An unknown stock gets 404 `<SYMBOL> isn't in the Nifty 500.`
  - `GET /api/stocks/{symbol}/days?limit=30` (1 to 250) returns `list[DayRow]`, with fields `date`, `close`, `change`, `change_pct` and `so_far`, newest first.
    - Each row's change is against the previous day's raw close. The oldest row has `null` only when there is no earlier day.
    - If the quote is `minute` and its bar's IST date is after the last daily date, a first row for that date uses the quote's price, with `so_far: true`.

- [ ] **Step 1: Write the failing tests**

```python
async def test_stock_month_points_and_52_weeks(...)
async def test_stock_today_points_from_intraday(...)
async def test_stock_without_history_starts_loading(...)   # "ABB" → history_loading True; load_history(["ABB.NS"]) once
async def test_stock_with_ampersand(...)                   # GET /api/stocks/M%26M → 200, symbol "M&M"
async def test_stock_unknown_is_404(...)                   # detail "NOPE isn't in the Nifty 500."
async def test_days_newest_first_with_changes(...)         # closes 100, 110, 99 → [99 (−10%), 110 (+10%), 100 (null)]
async def test_days_today_row_from_quote_so_far(...)
async def test_days_limit_bounds(...)                      # 0 and 251 → 422
```

- [ ] **Step 2: Run them and watch them fail:** `uv run pytest tests/market/test_stock_routes.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement it.**
- [ ] **Step 4: Run them and watch them pass:** the same command, then the full API suite and mypy. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(market): stock detail and day-by-day prices`

### Task 7: API client

**Files:**
- Modify: `packages/api-client/{openapi.json,src/schema.ts,src/index.ts,src/index.test.ts}`

**Interfaces:**
- Produces:

```ts
export type StockHit, QuoteOut, StockOut, ChartPoint, DayRow, SessionOut, WatchlistOut, WatchlistItemOut, PricesJobOut;
export type StockRange = "1d" | "1m" | "6m" | "1y";
api.searchStocks(q: string): Promise<StockHit[]>
api.getQuotes(symbols: string[]): Promise<QuoteOut[]>            // ?symbols=<each encoded>,<…>
api.getStock(symbol: string, range: StockRange): Promise<StockOut>
api.getStockDays(symbol: string, limit?: number): Promise<DayRow[]>
api.getSession(): Promise<SessionOut>
api.getWatchlists(): Promise<WatchlistOut[]>
api.createWatchlist(name: string): Promise<WatchlistOut>
api.renameWatchlist(id: number, name: string): Promise<WatchlistOut>
api.deleteWatchlist(id: number): Promise<void>
api.addToWatchlist(id: number, symbol: string): Promise<WatchlistOut>
api.removeFromWatchlist(id: number, symbol: string): Promise<WatchlistOut>
// call(): method "GET" | "POST" | "PUT" | "PATCH" | "DELETE"; a 204 resolves to undefined
```

- [ ] **Step 1: Write the failing tests:** `encodes symbols in paths` (`getStock("M&M", "1d")` fetches `/api/stocks/M%26M?range=1d`), `joins quote symbols` (`getQuotes(["M&M", "TCS"])` fetches `/api/quotes?symbols=M%26M,TCS`), and `sends PATCH and DELETE, and reads 204 as no body`.
- [ ] **Step 2: Run them and watch them fail:** `pnpm --filter @algo-trader/api-client test`. Expected: FAIL.
- [ ] **Step 3: Generate and implement:** `pnpm --filter @algo-trader/api-client generate`, then add the functions.
- [ ] **Step 4: Run them and watch them pass:** the same command, then `pnpm typecheck`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(api-client): stocks, quotes, session and watchlists`

### Task 8: Stock page

**Files:**
- Create: `apps/web/src/{symbols.ts,market.ts,marketFixtures.ts}`, `components/AddToWatchlist.tsx` with `AddToWatchlist.test.tsx`, `components/PriceChange.tsx`, `pages/StockPage.tsx` with `StockPage.test.tsx`
- Modify: `format.ts` and `format.test.ts`, `components/TimeChart.tsx`, `router.tsx` (`/stocks/$symbol`), `pages/PickPage.tsx` (Add to watchlist, and a link to the stock page)

**Interfaces:**
- Consumes: Task 7's client.
- Produces:

```ts
// format.ts
export function price(n: Num): string       // ₹1,284.50; ₹1,25,000.50
export function level(n: Num): string       // 24,612.30
export function signedInr(n: Num): string   // +₹15.20 / −₹109.00 / –
// symbols.ts
export function nseSymbol(s: string): string           // "RELIANCE.NS" → "RELIANCE"
// market.ts
export function useSession(): UseQueryResult<SessionOut>             // key ["session"], refetch 15 s
export function usePriceInterval(): number                            // 5_000 when open, else 60_000
export function useQuotes(symbols: string[]): UseQueryResult<QuoteOut[]>  // key ["quotes", ...symbols]; off when empty
export function asOfText(q: QuoteOut): string                         // copy from Global Constraints
export function staleText(s: SessionOut): string | null
// components
export function PriceChange({ change, changePct }: { change: number | null; changePct: number | null })
  // "▲ +₹15.20 (+1.2%)"; the arrow is aria-hidden; the accessible name is "up ₹15.20, up 1.2%"
export function AddToWatchlist({ symbol }: { symbol: string })
// TimeChart: new optional prop axis?: "days" | "minutes" (default "days"); "minutes" uses time() for ticks, tooltip and table
```

- **`AddToWatchlist`:**
  - **One list, stock not in it:** a button "Add to watchlist", with the visually hidden suffix ` (RELIANCE)`.
  - **One list, stock in it:** the text "In watchlist ✓" and a button "Remove", with the hidden suffix ` RELIANCE from My watchlist`.
  - **Several lists:** a button "Add to watchlist (RELIANCE)" or "In 2 lists (RELIANCE)", with `aria-expanded`. It opens a group, "Watchlists for RELIANCE", with one checkbox per list. Ticking or unticking one adds or removes the stock.
  - **Errors** show the API's detail in `role="alert"`.
  - It invalidates `["watchlists"]` after each change.
- **`StockPage`:**
  - **Heading:** the symbol as `h1`, with the company name as subtitle.
  - **Price:** the price, then `PriceChange`, then `asOfText`. `AddToWatchlist` sits in the page actions.
  - **Chart:** a radio group labelled "Chart range" (Today, 1M, 6M, 1Y; default 1M) above a `TimeChart` with one series, "Close". The summary says "Close went from ₹x on <day> to ₹y on <day>", or "at 9:15 am … at 11:42 am" for Today.
  - **Stats:** Open, High, Low, Previous close, 52-week low and 52-week high.
  - **"Day by day":** a table with Date, Close, Change and Change %, 30 rows, and a "Show more" button that loads 250. Today's row shows "so far".
  - **Missing history:** `Loading price history…`.
  - **Errors:** the API's message, such as `NOPE isn't in the Nifty 500.`
  - **Refresh:** the quote and day queries use `usePriceInterval()`.

- [ ] **Step 1: Write the failing tests**

```ts
// format.test.ts
expect(price(1284.5)).toBe("₹1,284.50"); expect(price(125000.5)).toBe("₹1,25,000.50");
expect(level(24612.3)).toBe("24,612.30"); expect(signedInr(15.2)).toBe("+₹15.20"); expect(signedInr(-109)).toBe("−₹109.00");
// StockPage.test.tsx (renderAt("/stocks/RELIANCE"), stubbed API)
it("shows the price, change and when it's from")   // "₹1,284.50", "▲ +₹15.20 (+1.2%)", "Delayed · as of 11:42 am"
it("switches the chart range")                      // click "Today" → GET /api/stocks/RELIANCE with range=1d
it("lists days newest first with today so far")
it("says when history is loading")                  // "Loading price history…"
it("shows the API's message for an unknown stock")  // "NOPE isn't in the Nifty 500."
// AddToWatchlist.test.tsx
it("adds to the only list")                          // POST /api/watchlists/1/items {symbol: "RELIANCE"} → "In watchlist ✓"
it("chooses among several lists")
it("shows a full list's message")                    // 409 detail in role=alert
```

- [ ] **Step 2: Run them and watch them fail:** `pnpm --filter web test`. Expected: FAIL.
- [ ] **Step 3: Implement it.**
- [ ] **Step 4: Run them and watch them pass:** `pnpm lint && pnpm typecheck && pnpm test`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(web): stock page and add to watchlist`

### Task 9: Broker layout and watchlists

**Files:**
- Create: `apps/web/src/useIsWide.ts`, `components/{MoreMenu,MarketHeader,WatchlistPanel}.tsx`, `components/WatchlistPanel.test.tsx`, `pages/HomePage.tsx`
- Modify: `layout.tsx` and `layout.test.tsx` (rewritten), `router.tsx` (`/` is `HomePage`; `/picks` is `TodayPage`), `components/PickList.tsx` (an `AddToWatchlist` next to each card, outside its link, given `nseSymbol(pick.symbol)`), `pages/TodayPage.tsx` (a link to "All strategies"), `test-utils.tsx` (`setWide(wide: boolean)`, which stubs `matchMedia`), and any page test whose links or stubs change

**Interfaces:**
- Consumes: Task 8's `market.ts`, `AddToWatchlist`, `PriceChange` and `price()`.
- Produces: `useIsWide(): boolean`, which is false when `matchMedia` is missing; `HomePage`; `WatchlistPanel`.

- **Layout:**
  - **Header:** a link "Algo Trader" to `/`, the tag `Practice money`, and `MarketHeader`. `MarketHeader` shows "NIFTY 50", `level()` and the percentage change, then the status label. It shows nothing if the session query fails.
  - **Banner:** `staleText` inside a `role="status"` warning notice.
  - **Phone:** `MoreMenu` in the header (a button named "More", with `aria-expanded`, showing links to Day trader, Plugins and System health), and a bottom `nav` named "Main" with Watchlist (`/`) and Strategies (`/picks`).
  - **Computer:** a top `nav` named "Main" with Strategies and `MoreMenu`, an `aside` named "Watchlist" holding `WatchlistPanel`, then the main area.
  - **Strategies is current** on `/picks`, `/strategies*` and `/runs/*`.
  - **Footer:** the footer copy, and a link to System health.
- **`HomePage`:** on a computer, `TodayPage`. On a phone, a page titled "Watchlist" with `WatchlistPanel`.
- **`WatchlistPanel`:**
  - **Lists:** a query on `["watchlists"]`. The list on screen is kept in state and falls back to the first list. With more than one list, a select labelled "Watchlist" chooses it; with one, its name is a heading.
  - **New list:** a "New list" button opens an inline form (an input "List name", then Save and Cancel), which saves the list and switches to it.
  - **Search:** an input of type search, labelled "Search stocks to add", queried after 250 ms. Each result has a link to its stock page and an "Add" button, with the hidden suffix ` ABB to My watchlist`, or "Added ✓", disabled, if the stock is already there.
  - **Rows:** each row links to `/stocks/$symbol` and shows the symbol, the name, `price()` and `PriceChange`.
  - **Edit:** an "Edit" button shows a "Remove" button on each row (hidden suffix ` RELIANCE`), plus "Rename list" and "Delete list". "Delete list" asks inline ("Delete My watchlist? This removes its N stocks.", then "Delete" or "Keep").
  - **Price time:** `asOfText` from the newest quote, under the list.
  - **Empty list:** the empty copy.
  - **Errors:** the API's detail in `role="alert"`.

- [ ] **Step 1: Write the failing tests**

```ts
// layout.test.tsx
it("phone: Watchlist and Strategies tabs, header and footer")   // nav Main links ["Watchlist", "Strategies"]; "Practice money"; "24,612.30"; "Open"; the footer copy
it("phone: More opens Day trader, Plugins and System health")
it("computer: watchlist beside the page, Strategies and More on top")  // setWide(true): complementary "Watchlist"; nav links ["Strategies"]
it("shows the stale banner")                                     // "Prices aren't updating. Last update 11:42 am."
it("marks Strategies current on a strategy page")
// WatchlistPanel.test.tsx (renderAt("/"))
it("lists stocks with price, change and as-of")
it("searches and adds a stock")                 // type "abb" → "Add ABB to My watchlist" → POST /api/watchlists/1/items {symbol: "ABB"} → ABB row
it("removes a stock in edit mode")
it("creates a list and switches to it")
it("falls back to the first list when the shown one is deleted")
it("shows the full-list message")
it("shows the empty state")
// TodayPage.test.tsx
it("adds a pick to the watchlist")              // "Add to watchlist (RELIANCE)" next to the pick
```

- [ ] **Step 2: Run them and watch them fail:** `pnpm --filter web test`. Expected: FAIL.
- [ ] **Step 3: Implement it.**
- [ ] **Step 4: Run them and watch them pass:** `pnpm lint && pnpm typecheck && pnpm test && pnpm build`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(web): broker layout and watchlists`

### Task 10: Health, end-to-end tests and docs

**Files:**
- Modify: `pages/HealthPage.tsx` with a new `HealthPage.test.tsx` case, `apps/web/e2e/smoke.spec.ts`, `apps/web/playwright.config.ts`, `CLAUDE.md`, `README.md`, `docs/specs/phase0_design.md`
- Create: `apps/web/e2e/desktop.spec.ts`

**Steps:**

- [ ] **Step 1: Write the failing tests**
  - **HealthPage:** a "Prices" section showing "Last fetched 11:42 am (12 stocks)", "Last error: …" and "Next try at …", from `GET /api/market/status`.
  - **e2e on the phone** (`smoke.spec.ts`, with every route mocked from `marketFixtures`):
    1. search "abb" → Add → open ABB → "Day by day" is visible;
    2. Strategies → "Add to watchlist (…)" on a pick → it shows "In watchlist ✓";
    3. More → Day trader → Alerts → Market clock (the M5 test, now reached through More);
    4. no sideways scroll at 393 px on Watchlist, a stock page and Strategies.
  - **e2e on a computer** (`desktop.spec.ts`): the project `desktop-chromium`, viewport 1280 × 800. The watchlist aside and today's picks are visible together, and clicking a watchlist row opens the stock page in the main area. In `playwright.config.ts`, each project gets a `testMatch`.

- [ ] **Step 2: Run them and watch them fail:** `pnpm --filter web test` and `pnpm --filter web e2e`. Expected: FAIL.
- [ ] **Step 3: Implement the Health section and finish the mocks.**
- [ ] **Step 4: Update the docs**
  - **`CLAUDE.md`:**
    - Layout: the modules are market, screener, watchlist and daytrader.
    - Remove the Backtests rule and the backtest commands. Add the commands `curl -s 'localhost:8100/api/stocks/search?q=rel'`, `curl -s 'localhost:8100/api/quotes?symbols=RELIANCE,TCS'`, `curl -s localhost:8100/api/market/session` and `curl -s localhost:8100/api/watchlists`.
    - The NRI rule becomes "Practice trades may be intraday. Real orders (Phase 2) for an NRI account are delivery (CNC) only."
  - **`README.md`:** line 3 no longer mentions backtesting.
  - **`phase0_design.md`:** in §9, M6 and M7 lines, and Phase 1 becomes M6 and M7 with sign-in still required before any deploy. In §3, the no-orders and no-intraday lines now cover Phase 0 only. In §5.1, the old paper-broker move points to the Mock Trading Design §6.

- [ ] **Step 5: Run all the checks**
  - Run: `cd apps/api && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
  - Then from the root: `pnpm lint && pnpm typecheck && pnpm test && pnpm build && pnpm --filter web e2e && pre-commit run --all-files`.
  - Expected: all pass.

- [ ] **Step 6: Check it for real**
  - Run `docker compose -f infra/docker-compose.yml up -d --build --wait`.
  - Add RELIANCE and ABB through `POST /api/watchlists/1/items`.
  - Within a minute, during market hours, `GET /api/quotes?symbols=RELIANCE,ABB` shows kind `minute`. Outside market hours it shows the last session.
  - `GET /api/stocks/ABB` has 52-week values once its history has loaded.
  - Take phone and computer screenshots and look at them.

- [ ] **Step 7: Commit:** `docs: M6 watchlists and prices`
