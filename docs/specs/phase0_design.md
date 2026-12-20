# Algo Trader — Phase 0 Design

| | |
|---|---|
| **Status** | Draft v0.1 — waiting for owner approval |
| **Date** | 13 Dec 2026 |
| **Repo** | `github.com/mkrstvm/algo-trader` (private) · local `/Volumes/work/algo-trader` |
| **Sister project** | AssetNest (`/Volumes/work/assetnest`): same stack and conventions |

## 1. Intent

A personal **strategy playground**: try trading ideas on real market data with no money at risk,
see the results and the reasoning, and only later point a proven strategy at a real Zerodha account.
It grows from one simple screener (Phase 0) to live automated trading (Phase 2). For that to work, data
sources, brokers and strategies must be **plug-and-play**: adding one must not mean rewriting the app.

**Success for Phase 0:** open the app and see today's **top 5 short-term** and **top 5 long-term** buys
from the Nifty 50. Each pick shows a plain-English reason. A backtest shows how each screen's picks did
on past dates compared with the Nifty 50.

## 2. Goals, non-goals, anti-goals

**Goals (Phase 0)**
1. A plugin framework with three kinds of plugin: **data source**, **strategy** and **broker**. Phase 0
   implements the first two; the broker interface is defined, with only a stub.
2. A Yahoo Finance data source with a local price cache.
3. Two strategies, "Pullback in an uptrend" (short term) and "Quality at a discount" (long term).
4. A backtest that replays a strategy over past dates with no look-ahead.
5. A clean web UI that works well on an iPhone and can be added to the home screen.
6. Code on GitHub in small, reviewable steps (one branch and PR per milestone).

**Non-goals (Phase 0)**
- No orders of any kind in Phase 0, paper or real. Practice trading arrives in M7 (see the
  [Mock Trading Design](mock_trading_design.md)).
- No intraday or real-time data in Phase 0, which uses daily candles only. Delayed 1-minute prices
  arrive in M6.
- No sign-in and no deployment. It runs on the Mac with Docker Compose. Sign-in (passkeys, as in
  AssetNest) is a hard requirement before any deploy.
- No fundamentals (P/E, ROE, debt). Yahoo's fundamentals for NSE stocks are patchy. They can come later as
  their own data-source capability.
- No native iOS app. The installable web app covers the iPhone for now.

**Anti-goals (failures even if it "works")**
- A pick without a reason. Every pick must say why it was chosen, in numbers and words.
- A backtest that peeks at future data. Every calculation for date *D* uses only data up to *D*.
- Any path to a real order without an explicit, separate switch. This applies from Phase 2.
- API keys, tokens or account details in git.
- Presenting results as advice. The UI states that this is an experiment, not investment advice.

## 3. Constraints

- **Match AssetNest's stack**, so there is one way of working:
  - backend: Python 3.13, uv, FastAPI, Pydantic v2, SQLAlchemy 2 async, Alembic, Postgres, APScheduler;
  - frontend: React + Vite + TypeScript, Tailwind, shadcn/ui, TanStack Router and Query, Recharts, and an
    API client generated from OpenAPI;
  - hosting and tooling: Caddy, Docker Compose, GitHub Actions, Ruff, mypy strict, pytest with
    testcontainers, Vitest, pnpm.
- **Later deploy:** its **own** Lightsail instance (Singapore), not the AssetNest box. Zerodha requires a
  static IP registered for API orders, and trading jobs must stay away from the finance vault.
- **Market:** NSE, prices in INR, IST market hours. The owner may be an NRI; if so, Zerodha allows
  **delivery (CNC) only, no intraday** for real orders, and Phase 2 strategies must respect this.
  Practice trades (M7) may be intraday.

## 4. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | New repo, same stack as AssetNest | More setup than a script, but one way of working and room to grow | **Chosen by owner** |
| B | A module inside AssetNest | One deploy, but it breaks AssetNest's "docs first" rules, mixes trading into the vault's security model, and the 1 GB box is too small | Rejected |
| C | Streamlit (Python-only UI) | Fastest start, but a different stack, poor on iPhone, and hard to grow into an app | Rejected |

## 5. Architecture

```
apps/api/                         FastAPI + APScheduler (Python, uv)
  src/algo_trader/
    core/                         settings, db, scheduler, plugin registry, shared types
    plugins/
      data/        yahoo.py       DataSource plugins       (later: kite.py)
      strategies/  pullback_uptrend.py, quality_discount.py
      brokers/     base.py only   Broker interface          (Phase 1: paper.py, Phase 2: kite.py)
    modules/
      market/      price cache, universe (Nifty 50), refresh job
      screener/    run a strategy for a date → ranked picks; store runs
      backtest/    replay a strategy over past dates; store results
  migrations/ tests/
apps/web/                         React SPA (installable web app)
packages/api-client/              generated TypeScript client
infra/docker-compose.yml          postgres + api (local); Caddy is added at the deploy milestone
docs/specs/ docs/plans/
```

### 5.1 Plugin contracts

The three plugin kinds live in `core/plugins.py`. Each plugin registers itself with a unique `id`, and the
app finds plugins through a registry that lists the plugin modules explicitly.

```python
class DataSource(Protocol):
    id: str; name: str
    def daily_bars(self, symbols: list[str], start: date, end: date) -> pd.DataFrame
        # columns: symbol, date, open, high, low, close, adj_close, volume

class Strategy(Protocol):
    id: str; name: str; horizon: Literal["short", "long"]
    summary: str                      # one paragraph, shown in the UI
    params: type[BaseModel]           # Pydantic model: defaults, bounds, labels → UI form
    hold_days: int                    # trading days a pick is held in the backtest
    min_history_days: int
    def rank(self, bars: pd.DataFrame, as_of: date, p: BaseModel) -> list[Pick]
        # must use only bars with date <= as_of

@dataclass
class Pick:
    symbol: str; score: float         # 0–100
    metrics: dict[str, float]         # e.g. {"rsi14": 38.2, "dip_from_20d_high_pct": -6.1}
    reasons: list[str]                # e.g. ["Above its 200-day average (uptrend)", "RSI 38: recent dip"]

class Broker(Protocol):               # defined now, implemented in Phase 1–2; Kite-shaped
    id: str; name: str; is_real_money: bool
    def place_order(...); def orders(); def positions(); def holdings(); def margins()
```

**Adding a strategy** means writing one file and adding one line to the registry. The UI builds the
parameters form from the `params` model, so it needs no UI code. The same goes for a data source or
broker. The paper broker is now the in-app practice broker of the [Mock Trading Design](mock_trading_design.md)
§6 (M7), with Zerodha-style charges; the Kite adapter waits for Phase 2.

### 5.2 Data

- **Universe:** the Nifty 50, from a dated list in `modules/market/universe/nifty50.csv` (Yahoo
  symbols, `RELIANCE.NS` and so on). The benchmark is `^NSEI`. Swapping in Nifty 100 or 500 later is a new
  CSV file.
- **Price cache (Postgres):** a `daily_bars` table with primary key `(source, symbol, date)`. The refresh
  fetches only the missing dates, and the first run loads 6 years.
- **Refresh:** an APScheduler job runs at **16:30 IST**, Monday to Friday, to update the bars and run both
  screens. A "Refresh now" button in the UI does the same.
- **Prices are floats** (`double precision`) for analysis. AssetNest's "no floats for money" rule
  applies here from Phase 1, when orders and P&L arrive (`Decimal` / paise).
- Adjusted close is used for returns, CAGR and backtests, and raw close for displayed prices.

### 5.3 Stored results

| Table | Holds |
|---|---|
| `daily_bars` | Cached candles |
| `screen_runs` | id, strategy_id, params (jsonb), as_of, data_source, created_at |
| `screen_picks` | run_id, rank, symbol, score, metrics (jsonb), reasons (jsonb) |
| `backtest_runs` | id, strategy_id, params, start, end, rebalance, status, summary (jsonb) |
| `backtest_periods` | run_id, as_of, picks (jsonb), pick_return, benchmark_return |

## 6. Phase 0 strategies

All indicators are computed with pandas; no TA-Lib. "Rank" below means percentile rank among the stocks
that pass the filters (0–1). Score = weighted sum × 100. If fewer than 5 stocks pass, the app shows fewer
and says so; it never pads the list.

### 6.1 Pullback in an uptrend (short term, hold ~4 weeks)

**Idea:** a stock in a healthy long-term uptrend that has had a short, normal dip and is starting to turn
back up. Buy strength while it is briefly on sale.

| Step | Rule (default, editable) |
|---|---|
| Filter: long trend up | Close > 200-day SMA **and** 50-day SMA > 200-day SMA |
| Filter: recent dip | RSI(14) between 30 and 50 |
| Filter: not collapsing | Close at most 12% below its 20-day high |
| Score 40% | Dip depth: `1 − close / 20-day high` (deeper is better, within the filter) |
| Score 30% | Trend strength: `SMA50 / SMA200 − 1` |
| Score 30% | Turn: `close / lowest low of last 5 days − 1` (bouncing off the low) |
| Hold | 20 trading days |

Example reason line: "Uptrend: 8% above its 200-day average · Dipped 6.1% from its 20-day high · RSI 38 ·
Up 2.4% from last week's low".

### 6.2 Quality at a discount (long term, hold ~1 year)

**Idea (the owner's):** a stock that is cheap now compared with its recent past, but whose history shows
steady growth, so it has a good chance of recovering. The guards exist to avoid "cheap because broken".

| Step | Rule (default, editable) |
|---|---|
| Filter: track record | At least 5 years of data; 5-year CAGR ≥ 10% |
| Filter: discount | Close ≤ 85% of its 52-week high (at least 15% off) |
| Guard: not a falling knife | 3-month return > −25% **and** close above its 20-day low by ≥ 1% |
| Score 40% | Discount: `1 − close / 52-week high` |
| Score 35% | Growth: 5-year CAGR |
| Score 25% | Steadiness: lower 1-year annualised volatility ranks higher |
| Hold | 250 trading days |

**Known limit, shown in the UI:** price history alone can't tell a temporary dip from a broken business.
Phase 0 has no fundamentals, so treat these as candidates to research, not buys.

## 7. Backtest

- **Method:** walk forward over past dates. The default rebalance is the first trading day of each month
  for the last 3 years (short) or 4 years (long; less data left after the 5-year history filter).
  On each date, run `rank()` with `as_of` = that date, take the top 5, equal weight, hold for `hold_days`,
  and compare with `^NSEI` over the same days.
- **Look-ahead test:** a unit test that hides every bar after `as_of` and checks that `rank()` returns the
  same result.
- **Results:** average return per period, hit rate (share of periods that beat the Nifty), average excess
  return, worst period, and a chart of cumulative picks vs Nifty. Charges are ignored in Phase 0 and the
  UI says so.
- **Known bias, shown in the UI:** today's Nifty 50 list is used for past dates (survivorship bias), which
  flatters results. A dated constituents history can fix this later.
- Backtests run as a background job; the UI polls their status.

## 8. UI

Mobile-first. A bottom tab bar on iPhone becomes a side menu on desktop. It has a web app manifest so it
can be added to the home screen, and a dark theme by default.

```
┌───────────────────────────────┐   Tabs: Today · Strategies · Backtests · Plugins
│ Today          as of 12 Dec ↻ │
│ SHORT TERM · Pullback in up…  │   Today: both top-5 lists, each card tappable
│ 1 ICICIBANK  ₹1,240  score 82 │   → pick detail: price chart (1y, SMA 50/200),
│   Uptrend +8% · dip 6% · RSI38│     all metrics, the reasons
│ 2 ...                         │
│ LONG TERM · Quality at a disc │   Strategies: plain-English explanation, the rules
│ 1 ...                         │     table, editable parameters, "Run now"
│ ⚠ Experiment, not advice      │   Backtests: start one, list of runs, result chart
└───────────────────────────────┘   Plugins: data sources, strategies, brokers
                                      (Kite shown as "Phase 2")
```

Formats follow AssetNest's content guidelines: `₹1,25,000`, `12 Dec 2026`, 12-hour time, and WCAG 2.2 AA.

## 9. Delivery: milestones, each its own branch and PR

| # | Milestone | Done when |
|---|---|---|
| M0 | Scaffold: repo, uv API, Vite web, compose (Postgres + api), CI, pre-commit, CLAUDE.md | `docker compose up` gives a health page; CI green |
| M1 | Plugin core + Yahoo data source + price cache + Nifty 50 universe + refresh job | Bars for 50 stocks cached; refresh fetches only new days |
| M2 | Strategy framework + both strategies + screener runs + API | `GET /api/screens/today` returns both top 5 lists with reasons; look-ahead tests pass |
| M3 | Backtest engine + API | A backtest of each strategy completes with summary metrics |
| M4 | Web UI: Today, pick detail, Strategies, Backtests, Plugins; installable | Usable on an iPhone-sized screen; Playwright smoke test |
| M5 | Day trader: the India Day Trader skills, paper only | Each skill runs from the app and shows its report |
| M6 | Watchlists and delayed prices: Nifty 500 search, stock page, day by day, broker layout; backtests removed | Watched stocks update every minute in market hours; phone and computer e2e |
| M7 (built 20 Dec 2026) | Practice broker: Savings account, orders (market, limit, stop-loss; CNC and MIS), portfolio and P&L | Buy and sell with practice money; charges and P&L match the design's worked examples |

**Later:**
- **Phase 1:** M6 and M7 (see the [Mock Trading Design](mock_trading_design.md)). Sign-in is still
  required before any deploy.
- **Deploy:** its own Lightsail instance with a static IP, and Caddy.
- **M5 Day trader** (owner's request, 17 Dec 2026): the India Day Trader skills run on paper from the app. See [Day Trader Design](day_trader_design.md).
- **M3 backtests were removed in M6** at the owner's request (18 Dec 2026).
- **Phase 2:** Kite data and broker plugins, with a real-money switch and limits.

Each milestone gets a detailed plan in `docs/plans/` before coding. Test first, as in AssetNest.

## 10. Calls made by Claude (owner to check)

- Repo name `algo-trader`, in `/Volumes/work/` next to AssetNest.
- Universe is the Nifty 50; daily candles; 6 years of history.
- The exact rules, weights and defaults of both strategies (§6). All of them are editable in the UI.
- Monthly rebalance and top 5 equal weight in backtests; no charges in Phase 0.
- No sign-in in Phase 0 because it runs only on the Mac; sign-in is required before any deploy.
- Prices as floats for analysis; `Decimal` from Phase 1, when money moves.
- Refresh at 16:30 IST, after the NSE close.

## 11. Left to the builder

- The plugin registry's internals; the indicator helper functions; the pandas data layout.
- The exact API route shapes (beyond `/api/screens/today`).
- Component structure, chart details and the colour palette within the AssetNest look.
