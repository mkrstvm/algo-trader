# Day Trader Section: Design (M5)

Status: **draft, waiting for the owner's approval.** Builds on [Phase 0 Design](phase0_design.md).

## 1. Why

The owner wants to use the **India Day Trader skill pack**
([niftytrader36/india-day-trader-skill](https://github.com/niftytrader36/india-day-trader-skill), MIT, 11
skills) from the app, not only by chatting with Claude: open a menu for each skill, read what it is for, run
it, and see the results. Day trading is paper only here.

The pack is installed for Claude Code in `~/.claude/skills/india-*` (commit `7417a8f`, read in full on
17 Dec 2026: standard-library Python, public data only, no secrets, no order placement in the scripts). The
app and the chat can be used side by side.

## 2. Goals

1. A **Day trader** tab with one card per skill: its name, what it is for in one plain sentence, its menu of
   actions, and when it last ran.
2. Each action is a small form (only the inputs that action needs, with defaults), a **Run** button, and the
   result: the skill's own readable report, plus tables built from the files it writes.
3. The one-trade flow is visible as steps: Scan → News → Entry → Exit → Replay → Size → Risk → Ticket, then
   Alerts. Each step says what it read from the step before and what it hands on.
4. A **paper account** view: cash, open positions, the trade log and today's risk, from the pack's own files.
5. Every run is kept (who ran what, when, with which inputs, and what it printed), so results can be viewed
   later.

## 3. Non-goals

- No real orders, no Kite connection, no Kite MCP from the app. The app is **paper only**.
- No rewrite of the pack's logic into native plugins (that was option B).
- No background watching loops from the app (`entry.py watch`, repeated alert polling). Runs are one-shot;
  the owner presses Check again, or uses Claude for live watching.
- No scheduling of day-trader runs in Phase 1.

## 4. Anti-goals (a failure even if it works)

- **Any path from the app to a real order.** The app forces `"paper": true` and refuses to run Broker
  actions if the pack's config says otherwise.
- **Free-form command lines.** The browser never sends a command or a file path; it sends an action id and
  typed inputs, and the API builds the arguments from an allowlist.
- **Trading data in git** (`trader-in/` and the run history are data).
- An approval the owner did not type: the paper "yes" is the owner's own typed word, passed through
  verbatim, exactly as the pack's gate expects.

## 5. Constraints

- `CLAUDE.md` rules hold: no secrets, no data files in git, test first, real Postgres in tests, formats and
  WCAG 2.2 AA as in M4, no `dangerouslySetInnerHTML`.
- NRI: Zerodha allows no intraday (MIS) for NRIs. The UI says so on the Day trader page: results here are
  for learning on paper; MIS trades could not move to a real NRI account.
- The pack's data is free and unofficial (Yahoo, NSE website); runs can be slow, rate-limited or fail. Each
  run has a timeout and a plain error.
- One API process (APScheduler must not run twice): runs are subprocesses, one at a time per skill.

## 6. Approaches

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | The API runs the pack's own scripts as subprocesses in a private workspace and the web app shows their reports and files | Fast, uses the pack's tested logic unchanged; the app runs third-party code, so it is pinned to a reviewed copy |
| B | Rewrite the skills as native data/strategy/broker plugins | Cleanest fit; weeks of work (about 650 KB of Python) |
| C | A viewer of `trader-in/` only; runs happen in the Claude chat | Least work; cannot run anything from the app, which is the point |

The owner chose **A** on 17 Dec 2026.

## 7. Design

### 7.1 The pack inside the app

- **Vendored, pinned copy:** `apps/api/vendor/india_day_trader/` holds the pack's `india-*/*.py`,
  `SKILL.md` files, example configs and `LICENSE`, from commit `7417a8f`, plus `VERSION` (the commit).
  No tests, no fixtures (they are real market data). Updating means a reviewed PR that replaces the folder.
  It is excluded from Ruff and mypy.
- It is copied into the Docker image, so the container needs no mount of the owner's home folder.

### 7.2 Workspace

- A Docker volume `daytrader` mounted at `/data/daytrader`; the scripts run with that as the working
  directory, so they read and write `/data/daytrader/trader-in/`. Setting:
  `ALGO_TRADER_DAYTRADER_DIR` (outside Docker it defaults to `./.daytrader`, which is gitignored).
- On first use the API writes the pack's config files from the examples, with `"paper": true`.

### 7.3 Module `modules/daytrader`

- **Catalogue** (`catalogue.py`): the 11 skills, each with `id`, `name`, `purpose` (one plain sentence),
  `step` (its place in the flow, or none), and its **actions**. An action has an `id`, a label, a one-line
  help text, the script and subcommand, and a Pydantic model of its inputs (bounded strings, enums, numbers;
  symbols must match `^[A-Z0-9&-]{1,20}$`). The UI builds the form from that model, as it does for
  strategy params.
- **Runner** (`runner.py`): builds `python -I <script> <subcommand> <args>` from the action and the
  validated inputs (argument list, never a shell), runs it in the workspace with a timeout (default 120 s,
  scanner of all NSE 600 s), captures stdout, stderr and the exit code, and lists the `trader-in` files it
  changed. One run at a time per skill (a second gets 409).
- **Runs table** `daytrader_runs`: `id, skill, action, inputs jsonb, status (running|done|failed|timeout),
  exit_code, stdout, stderr, files_changed jsonb, started_at, finished_at`. Runs go in the background like
  backtests; the UI polls.
- **State** (`state.py`): reads the known `trader-in` files (watchlist, entry, plan, orders, risk verdicts,
  portfolio, broker log, alerts) and returns them as typed JSON for the UI; a missing file is "not yet".

### 7.4 API

- `GET /api/daytrader/skills`: the catalogue, with each action's input schema and each skill's last run.
- `POST /api/daytrader/runs` `{skill, action, inputs}` → 202 `{id}`; 409 if that skill is running;
  422 on bad inputs.
- `GET /api/daytrader/runs?skill=` (newest first) and `GET /api/daytrader/runs/{id}`.
- `GET /api/daytrader/state`: the workspace files as above, plus `paper: true`.

### 7.5 Skills and menus

| Skill | Purpose shown in the app | Actions |
|---|---|---|
| Scanner | Finds stocks worth watching today: breakouts, flags, oversold bounces | Update stock list (Nifty 50 / 500 / all NSE) · Pre-market scan · Opening-range scan |
| News | What is new on your watchlist: NSE announcements and headlines | Check news (watchlist, or symbols; hours) |
| Entry | Tells you the moment to buy: a close above the opening range | Check one stock · Check the watchlist |
| Exit | Sets the stop-loss and target before you buy | Plan stop and target (stop rule, target rule) · Show plan |
| Time Machine | Replays the trade 10,000 times on past days and gives the odds after charges | Run replay |
| Budget | How many shares fit your max loss in ₹, charges included | Size the trade · Edit my limits |
| Risk | PASS or BLOCK against your rules before any order | Check orders |
| Broker (paper) | Shows the order ticket and records a paper fill when you type yes | Show tickets · Approve (type yes) · Decline · Close a position · Trade log |
| Alerts | Watches the stop, the target and the get-out-by time | Add from plan · Add a price alert · Check now · List · Market clock · Holidays |
| Analyst | Quarterly results from NSE filings: revenue, margins, profit, EPS | Analyse a company |
| Insiders | Promoter trades and big investors' bulk and block deals | Insider trades · Bulk and block deals · Investors · What is new |

The exact flags per action are settled in the plan from each script's `--help`.

### 7.6 Web

- New tab **Day trader** (`/daytrader`): a "Paper only" badge, the NRI note, the flow steps with a tick for
  each step that has a fresh file today, and the 11 skill cards.
- Skill page (`/daytrader/$skillId`): purpose, a short "how to use it" (2–3 lines from its `SKILL.md`),
  the actions menu; choosing one shows its form and **Run**. The result shows the report text (monospace,
  wrapped, no horizontal scroll at 375 px), the files it changed, and a link to the next step.
- Paper account (`/daytrader/account`): cash, positions, today's trades and risk used, the trade log.
- Run history per skill, each run openable.
- Approve: a text box where the owner types the reply; it is passed verbatim. The pack decides if it is a
  yes ("Not recorded" is shown as-is).

## 8. Testing

- Catalogue: every action's arguments are built from an allowlist; a symbol like `RELIANCE; rm` or
  `../x` is a 422.
- Runner, against a tiny fake script in tests (not the network): timeout, non-zero exit, 409 on a second
  run, files changed.
- Broker refuses when the workspace config has `"paper": false`.
- One offline smoke test per skill that the vendored script starts (`--help` exits 0).
- Web: Vitest for the skill page form and result; Playwright: open Day trader, run the market clock with
  the API mocked, see the report.

## 9. Milestone

**M5 Day trader**, branch `m5-day-trader`, plan in `docs/plans/<date>-m5-day-trader.md`. The Phase 1 paper
broker plugin (phase0_design §9) stays as planned and comes after; the pack's charges and tick rules are a
reference for it.

## 10. Calls made by Claude (owner to check)

- Vendor a pinned copy in the repo, not a mount of `~/tools`, so the Docker image is self-contained and
  updates are reviewed.
- Show the skill's own text report rather than redesigning each result; tables only for the shared files
  (watchlist, plan, orders, portfolio, log).
- One-shot runs only; no live watching loops from the app.
- No sign-in yet: the app still runs only on the Mac.
- Paper limits start at the pack's defaults, editable under Budget → Edit my limits: ₹50,000 paper money,
  ₹500 max loss a trade, ₹1,500 a day, 3 trades a day, product MIS, entries 09:30–14:45, `"paper": true`
  (not editable from the app).
- `.daytrader/` (the local workspace outside Docker) is added to `.gitignore` next to `trader-in/`.

## 11. Left to the builder

- Exact flags and defaults per action; per-action timeouts.
- How to detect files changed (mtime before and after is enough).
- The card layout and icons, following M4's components.
