# CLAUDE.md

Guidance for Claude (and any developer) working in this repository.

## What this is

Algo Trader is a personal **strategy playground** for one owner. It is a practice broker for NSE stocks: watchlists with delayed real prices, each day's price and change, and (from M7) practice trades with practice money. The strategies shortlist stocks and show each pick with its reasons, with no money at risk. Later, a proven strategy can be pointed at a real Zerodha account. Data sources, strategies and brokers are **plugins**: adding one must not mean rewriting the app.

It is an experiment, not investment advice, and the UI says so.

**Read before changing anything:** the approved docs in `docs/` are the source of truth.

| Doc                                                      | Use it for                                               |
| -------------------------------------------------------- | -------------------------------------------------------- |
| [Phase 0 Design](docs/specs/phase0_design.md)            | Goals, plugin contracts, strategies, milestones          |
| [Mock Trading Design](docs/specs/mock_trading_design.md) | Watchlists, delayed prices, the practice broker (M6, M7) |
| `docs/plans/<date>-<milestone>.md`                       | The detailed plan for the milestone in progress          |

If the code and a doc disagree, stop and ask. If a change needs something the docs don't call for (a table, service, screen or dependency), update the doc first and get the owner's approval.

The sister project AssetNest (`/Volumes/work/assetnest`) uses the same stack and conventions. When unsure how something is done, look there first.

## Layout

```
apps/api/           FastAPI API + APScheduler jobs (Python, uv)
  src/algo_trader/core/        settings, db, scheduler, plugin registry, shared types
  src/algo_trader/plugins/     data/, strategies/, brokers/ (one file per plugin; brokers/paper.py is the practice broker)
  src/algo_trader/modules/     market, screener, watchlist, daytrader, trading
  migrations/                  Alembic
  vendor/india_day_trader/     the India Day Trader skill pack, pinned (see its VERSION); not linted
  tests/
apps/web/           SPA (React, Vite, TypeScript), installable web app
packages/api-client/  TypeScript client (generated from the API's OpenAPI schema from M4)
infra/              docker-compose.yml (postgres + api)
scripts/            check-no-real-data.sh (pre-commit and CI)
docs/               specs/ and plans/
```

Each module owns its routes, models, services and tests. Modules call each other only through service functions, never by reading each other's tables.

## Commands

```bash
# Local services: Postgres on :5433, api on :8100 (AssetNest keeps :5432 and :8000)
cp infra/.env.example infra/.env
docker compose -f infra/docker-compose.yml up -d --build --wait

# Python (from apps/api). On the Mac (outside Docker) point at the compose Postgres:
export ALGO_TRADER_DATABASE_URL=postgresql+asyncpg://algo_trader:dev-only-password@localhost:5433/algo_trader
uv sync
uv run uvicorn algo_trader.main:create_app --factory --reload --port 8100   # stop the compose api first
uv run pytest                      # needs Docker: tests use testcontainers Postgres
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "<message>"   # always review the output by hand

# Market data (M1): refresh now (also runs at 16:30 IST, Mon–Fri), then check the cache
curl -X POST localhost:8100/api/market/refresh
curl -s localhost:8100/api/market/status
ALGO_TRADER_NETWORK_TESTS=1 uv run pytest -m network   # the one test that calls Yahoo

# Screener (M2): today's top 5 per strategy (runs them if the refresh job hasn't yet)
curl -s localhost:8100/api/screens/today
curl -s localhost:8100/api/strategies          # params schema and defaults per strategy
curl -s -X POST localhost:8100/api/screens/run -H 'content-type: application/json' \
  -d '{"strategy_id": "quality_discount", "params": {"min_cagr_pct": 15}}'

# Stocks, delayed prices and watchlists (M6). Prices: every minute in market hours, else every 15 min
curl -s 'localhost:8100/api/stocks/search?q=rel'     # Nifty 500 stocks by symbol or name
curl -s 'localhost:8100/api/quotes?symbols=RELIANCE,TCS'
curl -s localhost:8100/api/market/session            # open or closed, stale or not, the Nifty 50
curl -s 'localhost:8100/api/stocks/RELIANCE?range=1m' # quote, 52 weeks, chart points (1d|1m|6m|1y)
curl -s localhost:8100/api/stocks/RELIANCE/days      # day by day, newest first
curl -s localhost:8100/api/watchlists
curl -s -X POST localhost:8100/api/watchlists/1/items -H 'content-type: application/json' \
  -d '{"symbol": "ABB"}'

# Savings, practice orders and portfolio (M7). Money is integer paise (`*_paise`): 50000000 is ₹5,00,000
curl -s -X POST localhost:8100/api/savings/add -H 'content-type: application/json' \
  -d '{"amount_paise": 50000000}'
curl -s localhost:8100/api/savings                   # balance, blocked for waiting buys, available
curl -s localhost:8100/api/savings/entries           # the history, newest first (before_id for older)
curl -s -X POST localhost:8100/api/orders/preview -H 'content-type: application/json' \
  -d '{"tradingsymbol": "RELIANCE", "transaction_type": "BUY", "product": "CNC", "order_type": "LIMIT", "quantity": 10, "price_paise": 128000}'
curl -s -X POST localhost:8100/api/orders -H 'content-type: application/json' \
  -d '{"tradingsymbol": "RELIANCE", "transaction_type": "BUY", "product": "CNC", "order_type": "MARKET", "quantity": 10}'
curl -s localhost:8100/api/orders                    # newest first; POST /api/orders/{id}/cancel
curl -s localhost:8100/api/portfolio                 # summary, holdings (Delivery), intraday
curl -s 'localhost:8100/api/portfolio/days?limit=30' # P&L and total value by trading day
curl -s localhost:8100/api/portfolio/stocks/RELIANCE # your shares of one stock, P&L by day
curl -s -X PUT localhost:8100/api/trading/settings -H 'content-type: application/json' \
  -d '{"squareoff_at": "15:20"}'                     # intraday square-off, 15:00 to 15:25

# Day trader (M5): the 11 India Day Trader skills, paper only (runs in the background)
curl -s localhost:8100/api/daytrader/skills          # skills, menus, input schemas, last run
curl -s -X POST localhost:8100/api/daytrader/runs -H 'content-type: application/json' \
  -d '{"skill": "alerts", "action": "clock"}'
curl -s localhost:8100/api/daytrader/runs/1          # status, the skill's report, files changed
curl -s localhost:8100/api/daytrader/state           # the workspace's trader-in/ files

# TypeScript (from repo root)
pnpm install
pnpm dev                           # web on :5174, proxies /api to :8100
pnpm lint && pnpm typecheck && pnpm test
pnpm build
pnpm --filter web e2e              # Playwright smoke test, iPhone viewport, API mocked
pnpm --filter @algo-trader/api-client generate   # after changing an API route or model

# Before committing
pre-commit run --all-files
```

## Rules

### Safety (never break these)

- **No secrets or account details in git**: no API keys, Kite tokens, client IDs or `.env` files. `infra/.env.example` holds dummy `dev-only-…` values only.
- **No data files in git**, except the public index lists in `apps/api/src/algo_trader/modules/market/universe/*.csv`. The guard is `scripts/check-no-real-data.sh`.
- **No path to a real order without an explicit, separate switch** (from Phase 2). A broker plugin with `is_real_money = True` is never the default.
- No sign-in in Phase 0, so it runs only on the Mac. Sign-in (passkeys, as in AssetNest) is required before any deploy.
- The repository stays private.

### Strategies and data

- **Every pick has a reason**, in numbers and in words. A pick without `reasons` is a bug.
- **No look-ahead.** Every calculation for date _D_ uses only bars with `date <= D`. Each strategy has a test that hides every bar after `as_of` and gets the same result.
- If fewer than 5 stocks pass a screen, show fewer and say so. Never pad the list.
- Market prices are floats (`double precision`) for analysis. Practice money (M7: Savings, orders, holdings, P&L, charges) is **integer paise** (`BIGINT`, JSON `*_paise`), never floats. A price becomes paise only through `to_paise()`, and `Decimal` appears only in `charges.py` and the broker protocol's rupee fields.
- Use adjusted close for returns and CAGR, and raw close for displayed prices and day-by-day changes.
- Practice trades may be intraday. Real orders (Phase 2) for an NRI account are delivery (CNC) only.
- Symbols: the app and its API use NSE symbols (`RELIANCE`, `M&M`); the daily cache and the universe CSVs keep Yahoo's (`RELIANCE.NS`). Convert with `universe.nse()` and `universe.yahoo()`.
- **Day trader is paper only.** No action may pass a Kite or broker flag, and nothing in the app may set `"paper": false`. Actions are built from the catalogue's allowlist, never from a command line the browser sends. Updating the vendored pack is a reviewed PR that replaces the folder and its `VERSION`.

### Code

- Python 3.13+, Ruff, mypy strict, pytest.
- TypeScript in strict mode, ESLint, Prettier, Vitest (Playwright from M4).
- **Test first:** write a failing test, then the code, then commit. Tests run against a real Postgres via testcontainers, so don't mock the database. Market-data tests use made-up bars, never the network.
- Formats follow AssetNest's content guidelines: money as `₹1,25,000`, dates as `12 Dec 2026`, 12-hour time, WCAG 2.2 AA.
- No `dangerouslySetInnerHTML`, no inline scripts, no third-party scripts or analytics.
- Add as few dependencies as possible. Name each new one, and the reason for it, in the PR description.

### Workflow

- One branch and one PR per milestone (spec §9), following the milestone's plan in `docs/plans/`.
- CI must be green before merging.
- Commit messages end with the co-author line the session asks for.
- Don't push or open PRs unless the owner asks.
