# M7 Savings and Practice Trading Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A practice broker with practice money: a Savings account with its history, Buy and Sell with Zerodha-style charges, waiting orders that fill on delayed 1-minute prices, the 3:20 pm intraday square-off, and a Portfolio with live and day-by-day P&L.

**Architecture:**
- **Trading module (new), `modules/trading/`:** owns `savings_entries`, `orders`, `holdings` and `trading_settings`. Its services hold the rules (savings, placing, filling, the square-off, the close, P&L). It reads prices only through market service functions (`load_quotes`, `is_fresh`, `minute_bars_after`, `traded_on`, `session_at`).
- **Broker plugin:** `plugins/brokers/paper.py`, `PaperBroker` (`is_real_money = False`), implements the Kite-shaped `Broker` protocol in `core/broker.py` over those services. The registry lists it, `main.py` binds one to the database, and the order routes go through it.
- **Jobs:** the prices job also fetches held stocks and stocks in waiting orders, first. After each successful store it calls the trading module's `check_waiting`. A new every-minute broker tick runs the square-off and the close.
- **Web:** Savings, Orders, Portfolio and day-by-day P&L pages, an order ticket on the stock page, Buy and Sell on watchlist rows, "Your shares" on the stock page, and Trading settings under More. On a computer, `/` opens Portfolio.

**Tech Stack:** M6 stack. No new dependencies (Recharts draws the P&L bars).

**Spec:** [Mock Trading Design](../specs/mock_trading_design.md) §7.1, §7.4–§7.7, §7.9–§7.10, §8–§11 and §13 (M7).

## Global Constraints

- **Money:** integer paise everywhere: Python `int`, Postgres `BIGINT`, JSON fields named `*_paise`. Market data stays float rupees, and a price becomes paise only with `to_paise(x) = round(x * 100)`. `Decimal` appears only inside `charges.py` and in the broker protocol's rupee fields. No float money.
- **One lock:** every change to money, orders or holdings first takes `pg_advisory_xact_lock(hashtext('algo_trader.money'))`, then reads the balance and holdings.
- **Savings:** add from ₹1 to ₹100 crore per entry (100 to 100,000,000,000 paise), as often as you like. Take out from ₹1 up to the available amount. `balance_paise >= 0` is a CHECK on every entry. Available = balance − money blocked by waiting buys.
- **Times (IST):**
  - The market is **open** when `session_at(...)` says `open` (Monday to Friday, 09:15 to 15:30, not "no trading").
  - A **trading day** is one where `^NSEI` has a 1-minute bar from that day.
  - A **fresh price** is a quote of kind `minute` whose bar is from today and was fetched less than 3 minutes ago.
  - **Square-off:** the default is 15:20, settable from 15:00 to 15:25. **Close:** 15:35.
- **Order inputs:**
  - Quantity: 1 to 1,00,000 whole shares.
  - Limit and trigger prices: at least 1 paise, and within 20% of the latest price, inclusive (`ceil(latest × 0.8)` to `floor(latest × 1.2)` paise).
  - Stop-loss (`SL-M`) is SELL only, and its trigger must be below the latest price.
- **Charges, per executed order:** rates from zerodha.com/charges, checked 20 Dec 2026. Rounding is half-up to paise on the exact sum.
  - Brokerage: Delivery (CNC) ₹0. Intraday (MIS) is 0.03% or ₹20, whichever is lower.
  - STT: Delivery 0.1% on buys and sells. Intraday 0.025% on sells only.
  - NSE transaction charges: 0.00307%.
  - SEBI: ₹10 per crore.
  - Stamp duty, on buys only: Delivery 0.015%, Intraday 0.003%.
  - GST: 18% of brokerage + transaction + SEBI charges.
  - DP charge: ₹15.34, which includes its GST. It applies to the first Delivery sell fill of a stock on each IST day.
- **Kite names:** exchange `NSE`; `tradingsymbol`; `transaction_type` BUY or SELL; `product` CNC or MIS; `order_type` MARKET, LIMIT or SL-M; `quantity`; status OPEN, TRIGGER PENDING, COMPLETE, CANCELLED or REJECTED.
  - The UI words for those statuses are `Waiting`, `Waiting for trigger`, `Done`, `Cancelled` and `Rejected`.
  - The UI words for the products are `Delivery` and `Intraday`; for the order types, `Market`, `Limit` and `Stop-loss`.
- **Copy, verbatim** (`₹` amounts formatted as `inr_paise`, e.g. `₹4,52,300.00`):
  - Savings entries: `Added`, `Taken out`, `Bought 10 RELIANCE`, `Sold 10 RELIANCE`, `Charges, order #12`.
  - Add: `Add at least ₹1.00.`, `Add at most ₹100 crore at a time.` Take out: `Take out at least ₹1.00.`, `You can take out up to ₹X, your available money.`
  - Quantity: `Enter between 1 and 1,00,000 shares.` Limit: `Enter a limit price.` Trigger: `Enter a trigger price.`
  - Stop-loss: `Stop-loss is only for selling shares you hold.`, `The trigger price must be below the latest price (₹X).`
  - Price range: `The limit price must be within 20% of the latest price (₹A to ₹B).` For a trigger, the same with `trigger`.
  - No price: `There's no price for RELIANCE yet. Try again in a minute.`
  - Money: `Not enough money: this needs about ₹X and you have ₹Y available. Add money in Savings.`
  - Shares: `You have N free shares of RELIANCE to sell (Delivery).` / `You have no intraday shares of RELIANCE to sell. Intraday sells only shares bought intraday today.`
  - Intraday closed: `Intraday has closed for today. Choose Delivery, or place it after 3:30 pm for tomorrow.`
  - Charges above proceeds: `The charges (₹X) are more than this sale and your savings can cover.`
  - At the fill: `Not enough money at the fill price`. At the close: `Cancelled at market close`. At the square-off: `Cancelled at the intraday square-off`, and the square-off sell's tag is `Auto square-off`.
  - Cancel: `This order is no longer waiting.` Unknown order: `No such order.`
  - Settings: `Choose a time from 3:00 pm to 3:25 pm.`
  - Notes: `Fills now at about ₹X.` / `Waits until the price reaches ₹X.` / `Waits until the price falls to ₹X.` / `Waits for the market to open (9:15 am Monday).` / `Prices are delayed, so it fills on the next new price.`
- **Formats:** as M6. Money shows paise (`₹12,845.00`). P&L carries `+` or `−` with ▲ or ▼, and words for screen readers. Accessible names contain the visible label. WCAG 2.2 AA, 44 px targets.
- **Tests:** test first, against real Postgres, with fixed clocks and made-up bars. No network.
- **Git:** branch `m7-practice-broker` (from `m6-watchlists`), one or more commits per task, each message ending with the session's co-author line.

## Plan decisions (rulings on the spec)

1. **NSE transaction charges are 0.00307%** (zerodha.com/charges, 20 Dec 2026), not the vendored pack's 0.00297%. The design's table is updated in Task 1.
2. **The broker protocol uses Kite's field names with `Decimal` rupees** (`price`, `trigger_price`, `average_price`). The HTTP API uses `*_paise` integers (§7.9).
3. **Module `trading` owns the tables and rules, and `PaperBroker` wraps them.** This keeps module rules (tables private to a module) and the plugin rule (a Kite broker implements the same protocol).
4. **A fill from a bar is timed at that bar's start.** An immediate fill, or a square-off, is timed at the moment it happens. Day P&L uses these times.
5. **With no bar at placement, `placed_bar_at` is the placement time,** so a session's earlier bars, fetched later, never fill the order.
6. **A sell whose charges exceed what it brings in plus savings is refused** (a tiny sale against the ₹15.34 DP charge). This keeps the balance at or above zero.
7. **Extra route `GET /api/portfolio/stocks/{symbol}`** for the stock page's "Your shares" line and its "Your P&L" column. §14 leaves route names to the builder.
8. **Day-by-day "total value at the close"** is the savings balance at that day's end plus holdings at closing prices: the account's value.
9. **The preview returns a plain-words `note`** saying when the order would fill.
10. **Waiting orders are checked after every successful price store** (scheduled or on demand). The broker tick (square-off, close) runs every minute and is safe to repeat.

## Review Focus

1. **Openings that gap past the price** (a limit buy at ₹1,280 when the next bar opens at ₹1,270; a stop at ₹1,250 when the next bar opens at ₹1,240): the order fills at the open, not at its price. Tests in Task 4.
2. **A restart in the middle of the day:** waiting orders use `placed_bar_at` from the database, and the square-off and the close run again safely. Task 4's `test_square_off_and_close_are_safe_to_repeat`.
3. **Two orders at the same moment that together overspend:** one is refused. Task 3's `test_two_buys_at_once_cannot_overspend`.
4. **Holidays and stale prices:** bars from an earlier session never fill an order, and a stale quote never fills a market order at once. Task 4's `test_old_session_bars_fill_nothing` and Task 3's `test_stale_price_waits`.
5. **Selling every share:** the holding's cost goes to exactly 0, with nothing left over from rounding, and the realised P&L is exact. Task 3's `test_selling_everything_clears_the_cost`.

---

### Task 1: Charges

**Files:**
- Create: `apps/api/src/algo_trader/modules/trading/__init__.py`, `modules/trading/charges.py`, `modules/trading/money.py`
- Test: `apps/api/tests/trading/__init__.py`, `tests/trading/test_charges.py`, `tests/trading/test_money.py`
- Modify: `docs/specs/mock_trading_design.md` §7.6 charges table (NSE 0.00307%, checked 20 Dec 2026; DP includes GST)

**Interfaces:**
- Produces:
  - `money.to_paise(rupees: float) -> int`
  - `money.inr_paise(p: int) -> str` (`₹4,52,300.00`, `−₹15.34`)
  - `charges.RATES_CHECKED = date(2026, 12, 20)`
  - `type Product = Literal["CNC", "MIS"]` and `type Side = Literal["BUY", "SELL"]`
  - `@dataclass(frozen=True) class Charges`: `brokerage`, `stt`, `exchange`, `sebi`, `stamp`, `gst` and `dp` as unrounded `Decimal` rupees, and `total_paise: int`
  - `charges(product: Product, side: Side, value_paise: int, *, dp: bool = False) -> Charges`

- [ ] **Step 1: Write the failing tests**, pinning totals in paise:
  - `test_delivery_buy`: CNC BUY 1,284,500 → 1525
  - `test_intraday_buy`: MIS BUY 1,284,500 → 541
  - `test_intraday_sell`: MIS SELL 1,300,000 → 834
  - `test_delivery_sell_with_dp`: CNC SELL 1,300,000 with `dp=True` → 2883, and without it → 1349
  - `test_intraday_brokerage_caps_at_20`: MIS BUY 10,000,000 → brokerage `Decimal(20)`, total 3034. MIS SELL 10,000,000 → 5234.
  - `test_tiny_delivery_buy`: CNC BUY 10,000 → 12
  - `test_dp_only_on_delivery_sells`: `dp=True` on a CNC BUY or an MIS SELL adds nothing
  - Money: `to_paise(1253.5999755859375) == 125360`; `inr_paise(45230000) == "₹4,52,300.00"`, `inr_paise(-1534) == "−₹15.34"` and `inr_paise(5) == "₹0.05"`
- [ ] **Step 2: Run them and watch them fail:** `cd apps/api && uv run pytest tests/trading -q`. Expected: FAIL (no module).
- [ ] **Step 3: Implement** with the Global Constraints rates, as `Decimal` from strings.
- [ ] **Step 4: Run** `uv run pytest tests/trading -q`. Expected: PASS. Update the design's table.
- [ ] **Step 5: Commit:** `feat(trading): Zerodha-style charges and money helpers`

### Task 2: Tables and the Savings account

**Files:**
- Create: `modules/trading/models.py`, `modules/trading/savings.py`, `modules/trading/routes.py`, `migrations/versions/0009_practice_broker.py`
- Modify: `migrations/env.py` (import the trading models), `main.py` (include the router), `modules/__init__.py` docstring, `tests/conftest.py` `TABLES`, `tests/test_migrations.py` (head `0009_practice_broker`)
- Test: `tests/trading/conftest.py` (an `api` fixture like the watchlist one, with a fixed clock), `tests/trading/test_savings.py`

**Interfaces:**
- Produces:
  - **Models:**
    - `SavingsEntry`: `id` BIGINT identity; `at` timestamptz, not null; `kind` String(16) (`added`, `taken_out`, `buy`, `sell` or `charges`); `words` String(80); `amount_paise` BIGINT; `balance_paise` BIGINT with CHECK `>= 0`; `order_id` FK to `orders.id`, nullable.
    - `Order`: `id`; `created_at`; `tradingsymbol` String(32); `exchange` String(8) defaulting to `NSE`; `transaction_type`; `product`; `order_type`; `quantity` Integer; `price_paise` and `trigger_paise`, BIGINT nullable; `status` String(16), indexed; `status_message` String(160) nullable; `tag` String(32) nullable; `placed_bar_at` timestamptz, not null; `blocked_paise` BIGINT defaulting to 0; `fill_paise` BIGINT nullable; `filled_at` timestamptz nullable; `charges_paise` BIGINT nullable.
    - `Holding`: primary key (`tradingsymbol`, `product`); `shares` Integer with CHECK `>= 0`; `cost_paise` BIGINT with CHECK `>= 0`; `realised_paise` BIGINT defaulting to 0.
    - `TradingSettings`: `id` Integer primary key with CHECK `id = 1`; `squareoff_at` Time defaulting to 15:20.
  - **Savings service** (`savings.py`):
    - `MONEY_LOCK = "algo_trader.money"`; `class TradingError(Exception)` with `status` and `message`
    - `async lock_money(session)`
    - `@dataclass Balance(balance_paise, blocked_paise, available_paise)` and `async balance(session) -> Balance`. Blocked is the sum of `blocked_paise` over orders with status OPEN or TRIGGER PENDING.
    - `async post(session, kind, amount_paise, words, now, order_id=None) -> Entry`: the caller holds the lock. It appends an entry with `balance_after = last + amount` and raises `TradingError(409, …)` if that would be below 0.
    - `async add_money(session, amount_paise, now) -> Balance` and `async take_out(session, amount_paise, now) -> Balance`, with the copy and limits above
    - `@dataclass Entry(id, at, kind, words, amount_paise, balance_paise, order_id)` and `async entries(session, *, before_id: int | None, limit: int) -> list[Entry]`, newest first
  - **Routes:**
    - `GET /api/savings` → `{balance_paise, blocked_paise, available_paise}`
    - `GET /api/savings/entries?before_id=&limit=` (1 to 100, default 50) → `{entries: [...], next_before_id: int | null}`
    - `POST /api/savings/add` and `POST /api/savings/take-out`, each with body `{amount_paise}` → 200 with the Balance. Errors are 422 with the copy.

- [ ] **Step 1: Write the failing tests:**
  - `test_add_and_take_out_update_the_balance`: add ₹1,00,000, take out ₹25,000. The balance is 7,500,000 paise and the entries read `Taken out` −2,500,000 then `Added` +10,000,000, newest first.
  - `test_add_limits`: 99 paise → `Add at least ₹1.00.` and 100,000,000,001 paise → `Add at most ₹100 crore at a time.` Exactly 100,000,000,000 works.
  - `test_take_out_limits`: more than available → `You can take out up to ₹X, your available money.`, which also counts a blocked amount (insert a waiting order with `blocked_paise` directly).
  - `test_entries_page`: 5 entries with limit 2 → ids 5, 4, `next_before_id` 4; then 3, 2; then 1 and `null`.
  - `test_balance_check_holds_in_the_database`: inserting an entry with `balance_paise = -1` raises IntegrityError.
  - `test_take_out_waits_for_the_lock`: hold the lock in a second session, start a take-out, and check it hasn't written before the lock is released (the M6 pattern).
  - `test_migrations` head and `TABLES` updated.
- [ ] **Step 2: Run** `uv run pytest tests/trading tests/test_migrations.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the models, the migration (four tables, CHECKs, the `orders.status` index, a `trading_settings` row with id 1 inserted), the service and the routes.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(trading): savings account and the practice broker's tables`

### Task 3: Placing orders and immediate fills

**Files:**
- Create: `modules/trading/orders.py`
- Modify: `modules/market/quotes.py` (`QuoteView.fetched_at`, `FRESH_FOR`, `is_fresh`), `modules/trading/routes.py`
- Test: `tests/trading/test_orders.py`, `tests/market/test_quotes.py` (`is_fresh`)

**Interfaces:**
- Consumes: Task 2 (`lock_money`, `post`, `balance`, `TradingError`); Task 1 (`charges`, `to_paise`, `inr_paise`); market `load_quotes` and `session_at`.
- Produces:
  - **Market** (`quotes.py`): `QuoteView.fetched_at: datetime | None`; `FRESH_FOR = timedelta(minutes=3)`; `is_fresh(q: QuoteView, now: datetime) -> bool`
  - **Order types** (`orders.py`):
    - `@dataclass(frozen=True) OrderIn(tradingsymbol, transaction_type, product, order_type, quantity, price_paise, trigger_paise)`
    - `@dataclass(frozen=True) Market(price_paise: int | None, bar_at: datetime | None, fresh: bool, open: bool)`
    - `@dataclass(frozen=True) Preview(price_paise, value_paise, charges_paise, total_paise, available_paise, free_shares, note, errors: list[str])`
    - `@dataclass(frozen=True) OrderView` with every Order column and `name`
  - **Order functions** (`orders.py`):
    - `async free_shares(session, symbol, product) -> int`: holding shares minus waiting sells of that product
    - `async preview(session, order, market, now, squareoff_at) -> Preview`
    - `async place(session, order, market, now, squareoff_at) -> OrderView`: raises `TradingError(422, first error)`
    - `async cancel(session, order_id, now) -> OrderView`
    - `async list_orders(session, limit=100) -> list[OrderView]`, newest first
    - `async fill(session, order: Order, fill_paise: int, at: datetime, now: datetime) -> None`: the buy and sell bookkeeping, also used by Task 4
  - **History for new stocks:** placing an order on a stock outside the Nifty 50 with no daily bars calls `refresher.load_history([yahoo])`, as adding it to a watchlist does (§7.2).
  - **Routes:** `POST /api/orders/preview` → 200 Preview; `POST /api/orders` → 201 OrderOut, or 422 with the copy; `GET /api/orders?limit=`; `POST /api/orders/{id}/cancel` → 200, 404 `No such order.`, or 409 `This order is no longer waiting.`
  - **Bookkeeping in `fill`:**
    - **Buy:**
      - cost = qty × fill; charges via `charges(product, "BUY", cost)`.
      - If cost + charges > available + this order's block: REJECTED, `Not enough money at the fill price`.
      - Otherwise: `post("buy", −cost, "Bought N SYM")`, then `post("charges", −charges, "Charges, order #id")`. The holding gains the shares and the cost.
    - **Sell:**
      - proceeds = qty × fill; charges with `dp` = CNC and no other CNC sell of SYM filled that IST day.
      - Cost removed = `cost` if it sells every share, else `round_half_up(cost × qty / shares)`.
      - `realised += proceeds − removed`. Then `post("sell", +proceeds, "Sold N SYM")` and `post("charges", −charges, …)`.
    - **Both:** the order becomes COMPLETE with `fill_paise`, `filled_at = at`, `charges_paise` and `blocked_paise = 0`.
  - **Place:**
    - Take the lock, validate (the copy, in this order: stock, quantity, type and side, prices, intraday closed, shares or money), then insert.
    - A waiting buy blocks value + estimated charges.
    - It fills at once at `market.price_paise` if `market.open and market.fresh` and the order is MARKET, a LIMIT BUY with latest ≤ L, or a LIMIT SELL with latest ≥ L.
    - Otherwise it waits: status OPEN, or TRIGGER PENDING for SL-M.
    - `placed_bar_at = market.bar_at or now`.
    - MIS is refused from `squareoff_at` to 15:30 on weekdays.

- [ ] **Step 1: Write the failing tests** (a `market(price, fresh=True, open=True)` helper; savings funded through `add_money`):
  - `test_market_buy_fills_at_once`: buy 10 at 128,450, CNC. The order is COMPLETE at 128,450 with charges 1525. The entries read `Bought 10 RELIANCE` −1,284,500 and `Charges, order #1` −1525. The holding has 10 shares at cost 1,284,500.
  - `test_limit_buy_below_price_waits_and_blocks`: limit 128,000. OPEN, `blocked_paise` = 1,280,000 + charges, and available drops by that.
  - `test_marketable_limit_fills_at_latest`: limit buy at 129,000 with latest 128,450 → fills at 128,450.
  - `test_stale_price_waits`: a market buy with `fresh=False` is OPEN, not filled.
  - `test_closed_market_waits`: `open=False`. The note is `Waits for the market to open (9:15 am Monday).` on a Saturday.
  - `test_inputs_are_checked`: one assertion per copy line (quantity, limit missing, trigger missing, stop on BUY, 20% band, trigger above latest, no price).
  - `test_not_enough_money`: the message as in the copy, with no order row created.
  - `test_sell_needs_free_shares`: hold 10, a waiting sell of 6, then a sell of 5 → `You have 4 free shares of RELIANCE to sell (Delivery).`
  - `test_intraday_sell_needs_an_intraday_position`
  - `test_intraday_closed_after_square_off`: 15:22 IST with an MIS order → the copy. 15:31 → accepted and waiting.
  - `test_sell_realises_pnl_and_dp_once_a_day`: buy 10 at 100,000; sell 4 at 110,000 (DP charged); sell 3 at 120,000 the same day (no DP). Realised = 4×110,000 − 400,000 + 3×120,000 − 300,000.
  - `test_selling_everything_clears_the_cost`: buy 3 at 33,333, sell 3 → cost 0 and shares 0. Realised is exact.
  - `test_charges_above_proceeds_are_refused`: balance 0, holding 1 share at ₹5, CNC sell → the copy.
  - `test_cancel_releases_the_block` and `test_cancel_twice_is_409`.
  - `test_two_buys_at_once_cannot_overspend`: two sessions with `asyncio.gather` place buys that each fit alone but not together. Exactly one succeeds.
  - Routes: `test_preview_route` and `test_place_route_422` (the copy in `detail`).
  - `test_is_fresh`: from today and fetched 2 minutes ago → True. Fetched 4 minutes ago, or yesterday's bar → False.
- [ ] **Step 2: Run** `uv run pytest tests/trading tests/market/test_quotes.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** The routes build `Market` from `load_quotes` + `is_fresh` + `session_at`, and read `squareoff_at` from `trading_settings`.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(trading): place, preview and cancel orders, with immediate fills`

### Task 4: Waiting orders, the square-off and the close

**Files:**
- Create: `modules/trading/engine.py`
- Modify: `modules/market/quotes.py` (`minute_bars_after`, `traded_on`, the `after_store` hook in `PricesJob`), `modules/market/jobs.py` (`make_scheduler` gains the broker tick), `main.py` (the price provider is held + waiting + watched; `extra_symbols` includes held stocks outside the Nifty 50; the hook is wired)
- Test: `tests/trading/test_engine.py`, `tests/market/test_quotes.py`

**Interfaces:**
- Consumes: Task 3 (`fill`, `Order`), Task 2.
- Produces:
  - **Market:**
    - `@dataclass(frozen=True) MinuteBar(at, open, high, low, close)`
    - `async minute_bars_after(session, source_id, after: dict[str, datetime]) -> dict[str, list[MinuteBar]]`: bars strictly later, oldest first
    - `async traded_on(session, source_id, day: date) -> bool`: `^NSEI` has a bar from that IST day
    - `PricesJob(..., after_store: Callable[[], Awaitable[None]] | None = None)`, called after any fetch that stored bars; its errors are logged, never raised
  - **Engine** (`engine.py`):
    - `async check_waiting(session, source_id, now) -> list[int]`: the filled order ids
    - `async square_off(session, source_id, daily_source_id, now, squareoff_at) -> None`
    - `async close_day(session, source_id, now) -> None`
    - `class BrokerJob(sessionmaker, source_id, daily_source_id, clock)`: `async tick()` runs every minute. On a trading day it calls `square_off` if `now >= squareoff_at`, then `close_day` if `now >= 15:35`.
    - `async trading_symbols(session) -> list[str]`: held stocks first, then stocks in waiting orders
  - **The rules** (§7.6):
    - **Which bars:** for each waiting order, its stock's bars after `placed_bar_at`, in time order.
    - **Market:** fills at the first bar's open.
    - **Limit buy L:** the first bar with low ≤ L, at `min(L, open)`.
    - **Limit sell L:** the first bar with high ≥ L, at `max(L, open)`.
    - **SL-M sell T:** the first bar with low ≤ T, at `min(T, open)`.
    - **A fill that fails its money check** is REJECTED.
    - **Square-off:** cancel waiting MIS orders created before today's square-off time (`Cancelled at the intraday square-off`). Then, for each MIS holding with shares, insert a COMPLETE SELL MARKET MIS order tagged `Auto square-off` and fill it at the latest price from today's session (stale is fine).
    - **Close:** cancel waiting orders created before today 15:30 (`Cancelled at market close`).

- [ ] **Step 1: Write the failing tests** (bars stored with `store_bars`; orders placed through Task 3's `place`):
  - `test_market_order_fills_at_next_bar_open`
  - `test_limit_buy_fills_at_limit` and `test_limit_buy_gap_fills_at_open` (open 127,000 < L 128,000 → 127,000)
  - `test_limit_sell_fills_at_limit` and `test_limit_sell_gap_fills_at_open`
  - `test_stop_fills_at_trigger` and `test_stop_gap_fills_at_open`
  - `test_order_placed_on_saturday_fills_at_mondays_first_bar_open`
  - `test_old_session_bars_fill_nothing`: placed Friday 16:00; Friday's bars only (a holiday Monday) → still waiting
  - `test_bars_before_placement_never_fill`: no bars at placement; bars from earlier that day arrive later → no fill
  - `test_fill_rejected_when_the_price_jumped`: a market buy placed when closed, with a Monday open far above → REJECTED `Not enough money at the fill price` and the block released
  - `test_close_cancels_waiting_orders`: placed 11:00, `close_day` at 15:35 → `Cancelled at market close`. An order placed 15:40 is untouched.
  - `test_close_skips_a_day_without_trading`
  - `test_square_off_sells_intraday_positions`: an MIS position of 10 → a SELL order tagged `Auto square-off` at the latest price from today, and a waiting MIS limit cancelled
  - `test_square_off_and_close_are_safe_to_repeat`: run each twice → no second sale, no error
  - `test_prices_job_calls_after_store` and `test_trading_symbols_order`
- [ ] **Step 2: Run** `uv run pytest tests/trading tests/market -q`. Expected: FAIL.
- [ ] **Step 3: Implement**, and wire `main.py` and the scheduler (`broker` job, every minute, `coalesce=True`, `max_instances=1`, `misfire_grace_time=30`).
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(trading): waiting orders fill on new prices; square-off and close`

### Task 5: Portfolio, P&L, settings and the paper broker

**Files:**
- Create: `modules/trading/portfolio.py`, `core/broker.py`, `plugins/brokers/paper.py`
- Modify: `core/plugins.py` (the placeholder `Broker` is replaced by `core.broker.Broker`), `core/registry.py` (`brokers()` lists `PaperBroker()`), `modules/trading/routes.py`, `main.py` (`app.state.broker = PaperBroker(sessions, …)`; the order routes go through it), `tests/core/test_registry.py`
- Test: `tests/trading/test_portfolio.py`, `tests/trading/test_paper_broker.py`, `tests/trading/test_settings.py`

**Interfaces:**
- Consumes: Tasks 2–4; market `load_quotes` and `load_bars` (daily closes, raw `close`).
- Produces:
  - **Portfolio** (`portfolio.py`):
    - `@dataclass Row(tradingsymbol, name, product, shares, avg_paise, price_paise, value_paise, cost_paise, pnl_paise, pnl_pct, today_pnl_paise, day_change_pct)`
    - `@dataclass Summary(invested_paise, current_paise, pnl_paise, pnl_pct, today_pnl_paise, today_pct, realised_paise, charges_paise, overall_paise, available_paise)`
    - `async portfolio(session, daily_source_id, now) -> tuple[Summary, list[Row], list[Row]]`: holdings (CNC), then intraday (MIS)
    - `@dataclass DayPnl(date, pnl_paise, value_paise)` and `async day_pnl(session, daily_source_id, now, limit=30, symbol=None) -> list[DayPnl]`, newest first, with today first while it's a session day without a daily bar
    - `async stock_position(session, daily_source_id, symbol, now, limit=30)`: shares (CNC and MIS), average, P&L, today's P&L, and per-day `{date, shares, pnl_paise}`
  - **The day formula:**
    - P&L(D) = (shares at D's close × close(D) + money from D's sells) − (shares at D−1's close × close(D−1) + money spent on D's buys).
    - Fills exclude charges. Today uses the live price.
    - A missing close carries the previous one.
  - **Today's P&L** in the summary is the same formula for today, summed over stocks. Today's % = today's P&L ÷ value at the previous close (`None` if 0).
  - **The identity:** overall = realised + unrealised − charges = (balance + holdings value) − (sum added − sum taken out).
  - **Settings:** `GET /api/trading/settings` → `{squareoff_at: "15:20"}`. `PUT` with `{squareoff_at}` → 200, or 422 `Choose a time from 3:00 pm to 3:25 pm.`
  - **Routes:** `GET /api/portfolio`, `GET /api/portfolio/days?limit=` (1 to 250, default 30) and `GET /api/portfolio/stocks/{symbol}` (404 for an unknown stock)
  - **`core/broker.py`:**
    - Pydantic models `OrderParams`, `BrokerOrder`, `BrokerHolding`, `BrokerPosition` and `BrokerMargins`, with Kite's field names and `Decimal` rupees
    - `class Broker(Protocol)`: `id`, `name`, `is_real_money: ClassVar[bool]`, and async `place_order(params) -> BrokerOrder`, `cancel_order(order_id: int) -> BrokerOrder`, `orders()`, `positions()`, `holdings()`, `margins()`
  - **`PaperBroker`:** `id = "paper"`, `name = "Practice broker"`, `is_real_money = False`

- [ ] **Step 1: Write the failing tests:**
  - `test_day_pnl_with_buys_and_sells`:
    - Day 1: buy 10 at 100,000; close 101,000.
    - Day 2: sell 4 at 103,000 and buy 2 at 102,000; close 104,000.
    - Day 1 P&L = 10×101,000 − 10×100,000 = 100,000.
    - Day 2 P&L = (8×104,000 + 4×103,000) − (10×101,000 + 2×102,000) = 30,000.
  - `test_overall_identity`: after adds, a take-out, buys, sells and charges, `overall == balance + holdings value − net added == realised + unrealised − charges`
  - `test_summary_and_rows`: avg, value, P&L % and today's P&L for one holding with a live quote
  - `test_intraday_rows_are_separate`
  - `test_days_value_includes_savings`
  - `test_settings_range`: 14:59 and 15:26 → 422; 15:00 and 15:25 → saved; GET reads it back
  - `test_paper_broker_round_trip`: `place_order(OrderParams(... MARKET BUY 2 ...))` → COMPLETE; `holdings()` shows 2 with `average_price` as a Decimal; `margins().available_cash` dropped by cost + charges; `is_real_money is False`
  - `test_registry_lists_the_paper_broker` (updates `test_registry.py`)
- [ ] **Step 2: Run** `uv run pytest tests/trading tests/core -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy`. Expected: PASS.
- [ ] **Step 5: Commit:** `feat(trading): portfolio, day-by-day P&L, settings and the paper broker plugin`

### Task 6: API client

**Files:** `packages/api-client/src/index.ts`, `src/index.test.ts`, regenerated `openapi.json` and `schema.ts`; `apps/web/src/tradingFixtures.ts` (new)

**Interfaces:**
- Produces:
  - **Types:** `Balance`, `SavingsEntry`, `EntriesPage`, `OrderIn`, `OrderPreview`, `OrderOut`, `PortfolioOut`, `PortfolioRow`, `PortfolioSummary`, `DayPnlOut`, `StockPosition`, `TradingSettings`
  - **API calls:** `getSavings()`, `getSavingsEntries(beforeId?)`, `addMoney(paise)`, `takeOut(paise)`, `previewOrder(o)`, `placeOrder(o)`, `getOrders()`, `cancelOrder(id)`, `getPortfolio()`, `getPortfolioDays(limit?)`, `getStockPosition(symbol)`, `getTradingSettings()`, `putTradingSettings(t)`
  - **Fixtures:** `funded` (₹5,00,000), `relianceHolding`, `waitingOrder`, `doneOrder`, `portfolioOut`, `pnlDays`

- [ ] **Step 1:** Write client tests for the paths and bodies (`placeOrder` POSTs `/api/orders`; `getStockPosition("M&M")` uses `M%26M`). Run them and watch them fail.
- [ ] **Step 2:** Regenerate with `pnpm --filter @algo-trader/api-client generate`, then add the calls.
- [ ] **Step 3:** `pnpm lint && pnpm typecheck && pnpm test`. Expected: PASS. Commit `feat(api-client): savings, orders, portfolio and settings`.

### Task 7: Web: Savings

**Files:**
- Create: `pages/SavingsPage.tsx` with `SavingsPage.test.tsx`
- Modify: `format.ts` (`paise(p)` → `₹12,845.00`, `signedPaise(p)`, and `rupeesToPaise(text) -> number | null`, which accepts `1,280.5` and rejects 3 decimals, negatives and non-numbers), `format.test.ts`, `router.tsx` (`/savings`)

**Steps:**
- [ ] **Step 1: Write the failing tests:**
  - The page shows Balance, `Blocked for waiting orders` and Available.
  - Quick-add buttons `Add ₹10,000`, `Add ₹1,00,000` and `Add ₹10,00,000` call `addMoney` with 1,000,000, 10,000,000 and 100,000,000.
  - An "Amount" form adds any amount, and a Take out form; API errors show in `role="alert"`.
  - A History table (Date and time, What happened, Amount, Balance after) with `Show older` when `next_before_id` is set.
  - The `rupeesToPaise` cases.
- [ ] **Step 2: Implement.** Run `pnpm lint && pnpm typecheck && pnpm test`. Expected: PASS. Commit `feat(web): savings account`.

### Task 8: Web: order ticket and Orders

**Files:**
- Create: `components/OrderTicket.tsx` with its test, `pages/OrdersPage.tsx` with its test
- Modify: `pages/StockPage.tsx` (Buy and Sell; `?trade=buy|sell` opens the ticket), `components/WatchlistPanel.tsx` (on a computer, Buy and Sell links on each row show on hover or focus), `router.tsx` (`/orders`; the stock route validates `trade`)

**Steps:**
- [ ] **Step 1: Write the failing tests:**
  - **The ticket:**
    - Radio groups `Product` (Delivery, Intraday, each with a helper line: `Keep the shares as long as you like.` / `The app sells them at 3:20 pm today.`, using the settings time) and `Order type` (Market, Limit, and Stop-loss only when selling).
    - A `Shares` number input; `Limit price` or `Trigger price` inputs when needed.
    - The preview line `Cost ≈ ₹12,845.00 · Charges ≈ ₹15.25`, `Available in Savings ₹…`, the note, and errors in `role="alert"`.
    - The submit button reads `Buy 10 shares` / `Sell 10 shares`. After placing, `role="status"` shows `Done: bought 10 RELIANCE at ₹1,284.50.` or `Waiting: buy 10 RELIANCE at ₹1,280.00.` with a link to Orders.
    - The preview is re-requested 300 ms after the inputs stop changing.
  - **The stock page:** `Buy` always shows; `Sell` shows only when you hold shares (from `getStockPosition`).
  - **The Orders page:** `Waiting` (with `Cancel <SYM>` buttons), then `Done and cancelled`, with the status words and reasons. Empty: `No orders yet. Buy from a stock's page.`
  - **The watchlist row** on a computer: `Buy RELIANCE` and `Sell RELIANCE` links to `/stocks/RELIANCE?trade=buy` or `sell`.
  - **Help:** the Orders page has a `How practice trading works` disclosure with the known limits (§11): prices are free and delayed, a minute or more behind, and can miss a minute; splits, bonuses and dividends don't change your holdings; fills are idealised, with no slippage and no partial fills, and real fills can be worse.
- [ ] **Step 2: Implement.** Run `pnpm lint && pnpm typecheck && pnpm test`. Expected: PASS. Commit `feat(web): order ticket, Buy and Sell, and Orders`.

### Task 9: Web: Portfolio, day-by-day P&L, layout and settings

**Files:**
- Create: `pages/PortfolioPage.tsx`, `pages/DayPnlPage.tsx` and `pages/TradingSettingsPage.tsx`, each with a test
- Modify: `layout.tsx`, `components/MoreMenu.tsx`, `pages/HomePage.tsx`, `pages/StockPage.tsx`, `router.tsx`, `layout.test.tsx`

**Steps:**
- [ ] **Step 1: Write the failing tests:**
  - **Portfolio:**
    - Summary tiles: Invested, Current value, P&L, Today's P&L; then Realised from sales, Charges paid, Overall; then `Savings available ₹…`.
    - `Holdings` and `Intraday` tables (Stock, Shares, Avg cost, Price, Value, P&L, Today). The intraday heading says `Sells at 3:20 pm`.
    - Each row links to the stock page.
    - Empty: `You don't hold any shares yet. Find a stock in your watchlist or Strategies and tap Buy.` and, with no money, `Add practice money in Savings first.`
  - **Day-by-day P&L:** a bar chart (gains up, losses down) with a text summary, and a table (Date, P&L that day, Value at close).
  - **The stock page:** `Your shares: 10 · avg ₹1,250.00 · P&L +₹345.00 (+2.76%) · today +₹152.00`, and the day-by-day table gains `Your shares` and `Your P&L` columns when you hold or held the stock.
  - **Settings:** `Square-off time` select, 3:00 pm to 3:25 pm in 5-minute steps, then save.
  - **Layout:**
    - The phone bottom nav: Watchlist, Portfolio, Orders, Savings, Strategies.
    - On a computer, the top nav: Portfolio, Orders, Savings, Strategies, More, plus `Savings ₹…` in the header.
    - On a computer, `/` is Portfolio.
    - More gains `Trading settings`.
- [ ] **Step 2: Implement.** Run `pnpm lint && pnpm typecheck && pnpm test && pnpm build`. Expected: PASS. Commit `feat(web): portfolio, day-by-day P&L and trading settings`.

### Task 10: End-to-end, docs and the real check

**Files:** `apps/web/e2e/mockApi.ts`, `e2e/smoke.spec.ts`, `e2e/desktop.spec.ts`, `CLAUDE.md`, `README.md`, `docs/specs/phase0_design.md` §9 (M7 built)

**Steps:**
- [ ] **Step 1:** Write the e2e tests and watch them fail:
  - **Phone:** Savings → `Add ₹1,00,000`; search RELIANCE → open it → Buy 10 (Market) → `Done: bought 10 RELIANCE…` → Portfolio shows RELIANCE with 10 shares; Orders shows it Done; no sideways scroll on the new pages.
  - **Computer:** `/` shows Portfolio beside the watchlist.
  - The mock becomes stateful for savings, orders and portfolio.
- [ ] **Step 2:** Implement the mock. `pnpm --filter web e2e`. Expected: PASS.
- [ ] **Step 3: Docs:**
  - **`CLAUDE.md`:** the modules list gains `trading`; the commands gain savings, orders and portfolio `curl`s; the money rule now applies (practice money is paise).
  - **The README:** M7.
  - **`phase0_design.md` §9:** M7 marked built.
- [ ] **Step 4: Run every check:**
  - API: `cd apps/api && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
  - Web, from the root: `pnpm lint && pnpm typecheck && pnpm test && pnpm build && pnpm --filter web e2e && pre-commit run --all-files`.
  - Expected: all pass.
- [ ] **Step 5: Real check:**
  - Rebuild Docker, then add ₹5,00,000.
  - Place a limit buy (the market is closed at the weekend): it waits and blocks money. Cancel it, and the block is released.
  - Place a Delivery market buy while closed: it waits for Monday's open.
  - Screenshots of Portfolio, Savings, Orders and the ticket, on phone and computer, looked at.
- [ ] **Step 6: Commit:** `docs: M7 savings and practice trading`
