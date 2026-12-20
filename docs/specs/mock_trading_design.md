# Mock Trading: Design (M6–M7)

Status: **approved by the owner on 18 Dec 2026.** Builds on [Phase 0 Design](phase0_design.md) and
replaces its Phase 1 line (see §10).

## 1. Why

The owner wants Algo Trader to become their **practice trading app**: trade pretend money at real NSE
prices, in screens that look and work like a broker's (buy, hold, sell), simple enough for someone who is
not an expert. Practice comes first. The long-term plan is to place real orders at Zerodha from the same
app (Phase 2), so the practice broker has the same shape as Kite's and can be swapped for it.

What the owner asked for (18 Dec 2026), in short:

- watchlists to track prices;
- each stock's day-by-day prices and what each day did to their money;
- a savings account that holds pretend money, as much as they like, with a transaction history;
- a P&L view (money invested against its current value) that updates live;
- a trading view to buy and sell;
- prices from third-party vendors, delayed prices being fine for now;
- the Strategies section kept as it is, with "add to watchlist" from every view.

They also asked for Backtests to be removed and for intraday to be allowed, since it's practice.

## 2. Goals

1. **Broker-style layout.** On a phone: bottom tabs for Watchlist, Portfolio, Orders, Savings and Strategies,
   plus a More menu for Day trader, Plugins and System health. On a computer: the watchlist is always on the
   left and everything else is on the right.
2. **Watchlists** (M6): named lists of stocks showing the latest price and the day's change, updated while the
   market is open. Stocks are added by searching the Nifty 500 by name or symbol, or from any stock page or
   strategy pick.
3. **Stock page** (M6): the price now, a chart (today, 1 month, 6 months, 1 year), the day's range, and a
   day-by-day table of closing prices. From M7 it also shows your shares and what each day did to your money.
4. **Savings account** (M7): add any amount of pretend money, take it out, and see every movement with the
   balance after it.
5. **Buy and sell** (M7): Market, Limit and Stop-loss orders, as Delivery or Intraday, with the cost and
   charges shown before the order is placed.
6. **Portfolio and P&L** (M7): invested, current value, total P&L and today's P&L, all live; holdings and
   intraday positions; a day-by-day P&L list.
7. **Backtests removed** (M6).

## 3. Non-goals

- Real orders, a Kite connection and live (undelayed) prices. These are Phase 2.
- Borrowing (margin or leverage), selling shares you don't own (short selling), futures and options, BSE,
  commodities and currencies.
- GTT, bracket, cover, iceberg and basket orders. No changing an open order (cancel it and place a new one
  instead), and no partial fills.
- Dividends, splits and bonuses: holdings are not adjusted for them (see §11).
- Tax reports and contract notes.
- Price alerts and notifications. The Day trader's Alerts skill covers alerts.
- Chart indicators, drawing tools and market depth.
- Sign-in. It is still required before any deploy, as before.
- Moving the old `~/algo-paper-trader` EMA/VWAP strategy into the app. It stays for later.

## 4. Anti-goals (a failure even if it works)

- **Any path to a real order.** The only broker is the practice broker (`is_real_money = False`). Nothing in
  M6 or M7 adds a way to choose another broker.
- **A delayed price shown as live.** Every price says "Delayed" and gives its time.
- **An order filled on a stale price** (see §7.6).
- **A balance below zero, or a sale of more shares than you hold**, even after two quick taps.
- **Looking like a copy of a real broker.** No Zerodha (or other broker) name, logo or colours. The only
  mention is "Zerodha-style charges".
- **An expert terminal.** Every form shows only what a beginner needs, with one line of help.

## 5. Constraints

- The `CLAUDE.md` rules hold:
  - no secrets and no data files in git (the Nifty 500 list is a public index list, which is allowed in
    `universe/`);
  - test first, with real Postgres and no network in tests;
  - formats: ₹1,25,000, 12 Dec 2026 and 12-hour time;
  - WCAG 2.2 AA, and no `dangerouslySetInnerHTML`.
- **Money is paise (integers) from M7 on**: balances, costs, charges and P&L. Market data (bars) stays as
  floats, as now. A price is converted to paise, rounded half up, when it becomes money: a fill, a value or a
  P&L.
- **One API process**, because APScheduler must run only once. Changes to money are serialised with a lock on
  the account, so two quick orders can't overspend.
- **Free data is unofficial.** Yahoo can be slow, can refuse requests (HTTP 429) and can miss a minute. When
  that happens the app keeps working on the last prices and says so.
- **No new dependencies expected.** yfinance, APScheduler and Recharts (already used by `TimeChart`) cover
  this.
- Times are stored in UTC and shown in IST (Asia/Kolkata).

## 6. Approaches

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | A practice broker inside the app, with its records in Postgres and money in paise, behind a Kite-shaped broker interface | Most work. In return: correct money, live P&L, and Kite can replace it later without changing the screens |
| B | Move the old `~/algo-paper-trader/paper_broker.py` into `plugins/`, as the Phase 0 plan said | Small, but it keeps money as floats in a JSON file, only knows intraday market orders, and a second buy of a stock replaces the first instead of adding to it. Fixing that would be a rewrite |
| C | Use the Day trader pack's paper broker | It already exists, but it keeps its account in files and runs one command at a time, so it can't give live P&L or proper screens |

Prices are fetched by polling delayed quotes (chosen). Streaming waits for Kite's WebSocket in Phase 2:
prices that change once a minute don't need a stream, so the screens poll the API.

The owner chose A and delayed prices on 18 Dec 2026.

## 7. Design

### 7.1 Layout

Phone (the e2e viewport):

```
┌─────────────────────────────────────┐
│ Algo Trader  [Practice money]    ⋯  │  ⋯ = More: Day trader, Plugins, System health
│ NIFTY 50 24,612.30 ▲ +0.42%  Open   │
├─────────────────────────────────────┤
│ My watchlist ▾              + New   │
│ [ Search stocks to add          ]   │
│ RELIANCE                ₹1,284.50   │
│ Reliance Industries    ▲ +1.20%     │
│ TCS                     ₹3,410.00   │
│ Tata Consultancy       ▼ −0.40%     │
│ Delayed · as of 11:42 am            │
├─────────────────────────────────────┤
│ Watchlist Portfolio Orders Savings Strategies │
└─────────────────────────────────────┘
```

Computer:

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│ Algo Trader [Practice money]  NIFTY 50 24,612.30 ▲+0.42%  Open · Delayed 11:42 am │
│           Portfolio   Orders   Savings   Strategies   More ▾        Savings ₹4,52,300 │
├────────────────────────────┬──────────────────────────────────────────────────────┤
│ My watchlist ▾     + New   │  (the page you are on: Portfolio by default)          │
│ [ Search stocks to add  ]  │                                                      │
│ RELIANCE  1,284.50 ▲+1.20% │                                                      │
│ TCS       3,410.00 ▼−0.40% │                                                      │
│   (on hover or focus: Buy  Sell)                                                  │
└────────────────────────────┴──────────────────────────────────────────────────────┘
```

- **What opens first:** the phone opens on Watchlist. The computer opens on Portfolio, with the watchlist on
  the left.
- **Strategies:** the tab opens on today's picks (the current Today page), with the strategy list one tap
  away. The pages themselves stay as they are.
- **More:** Day trader, Plugins and System health move under More, unchanged. The Day trader keeps its own
  separate paper account.
- **Look:** the app keeps its dark colours and fonts.
  - Gains use the `gain` colour with ▲ and +, and losses use the `loss` colour with ▼ and −. Colour is
    never the only signal.
  - Numbers are right-aligned, in tabular figures.
- **Footer:** "Experiment, not investment advice. Prices from Yahoo Finance, delayed."
- **Market status in the header:**
  - **Open:** Monday to Friday, 09:15 to 15:30 IST.
  - **Closed · opens 9:15 am tomorrow** (or the day's name, such as "Monday").
  - **No trading today:** it's a weekday during market hours, the 09:30 fetch for `^NSEI` succeeded, and it
    returned no bar from today. That's an NSE holiday, so no holiday list is needed.
- **Banner:** when the last successful price fetch during market hours is more than 3 minutes old, the page
  says "Prices aren't updating. Last update 11:42 am."

### 7.2 Stocks and prices (M6)

- **Stock list:** the Nifty 500, from NSE's public index list, saved as `universe/nifty500.csv` in the same
  format as `nifty50.csv` (symbol, name, industry). Search matches the symbol or the company name, ignoring
  case, and returns up to 20 results. Only Nifty 500 stocks can be added to a watchlist or traded.
- **Symbols:** new tables and routes use the NSE symbol (`RELIANCE`), as Kite does. The data source maps it to
  its own form (`RELIANCE.NS`). The daily price cache keeps the source's own symbols, as now.
- **Delayed prices:** `DataSource` gains `intraday_bars(symbols, day)`, which returns 1-minute bars with the
  columns symbol, at, open, high, low, close and volume. Yahoo implements it with yfinance at a 1-minute
  interval.
- **Prices job:**
  - **When:** every 60 s, Monday to Friday, 09:14 to 15:35 IST.
  - **Which stocks:** those in any watchlist, any you hold, and any in a waiting order, plus `^NSEI`.
  - **What it stores:**
    - the day's 1-minute bars, in `intraday_bars` (kept for 7 days);
    - the latest quote for each stock, in `quotes`: last price, previous close (from the daily cache), the
      day's open, high and low, volume, the time of the latest bar, and when it was fetched.
  - **Overlap:** if the previous run is still going, it skips this one.
  - **Priority and back-off:** stocks you hold and stocks in waiting orders are fetched first. If Yahoo refuses
    requests (HTTP 429), the job backs off and the "Prices aren't updating" banner shows.
  - **From M7:** after each run, the practice broker checks the waiting orders.
- **Stocks without a quote:** outside market hours, or for a stock with no quote yet (just added or just
  viewed), the app fetches once on demand. If that fails it shows the latest daily close, labelled with its
  date.
- **Daily history for new stocks:** when a stock outside the Nifty 50 is first added or held, one year of daily
  bars is fetched in the background. From then on the 16:30 refresh includes every tracked stock. Strategies
  still screen only the Nifty 50.
- **Screen refresh:** screens that show prices refetch every 5 s while the market is open and every 60 s when
  it's closed.
- **System health** shows the prices job: last run, number of stocks, and the last error.

### 7.3 Watchlists (M6)

- Up to 10 lists, with up to 50 stocks each. The first visit creates "My watchlist". You can create, rename and
  delete lists (with a confirmation), and add or remove stocks.
- Each row shows the symbol, the company name, the price, and the day's change in ₹ and %. Tapping a row opens
  the stock page. On a computer, rows show Buy and Sell buttons on hover or focus (from M7).
- "Add to watchlist" appears on the stock page, in search results, and on every strategy pick (on the Today,
  strategy and pick pages). With more than one list, you choose which one. A stock already in a list shows ✓.

### 7.4 Stock page (M6, extended in M7)

```
┌─────────────────────────────────────┐
│ ← RELIANCE · Reliance Industries    │
│ ₹1,284.50   ▲ +₹15.20 (+1.20%)      │
│ Delayed · as of 11:42 am            │
│ [ Buy ]  [ Sell ]  [ + Watchlist ]  │   Buy and Sell from M7; Sell only if you hold some
│ [Today] [1M] [6M] [1Y]              │
│ ╭─────────── price line ─────────╮  │
│ Day: open 1,270 · high 1,290 · low 1,268 · prev close 1,269.30 │
│ 52 weeks: low 1,115 · high 1,608    │
│ Your shares (M7): 10 · avg ₹1,250 · P&L +₹345 (+2.76%) · today +₹152 │
│ Day by day                          │
│ Date        Close     Change   Your P&L (M7) │
│ 18 Dec 2026 1,284.50  +1.20%   +₹152 so far  │
│ 17 Dec 2026 1,269.30  −0.85%   −₹109         │
└─────────────────────────────────────┘
```

- **Day by day:** the last 30 trading days, with more on request (up to one year). Each row shows the date,
  close, and the change in ₹ and %. From M7 it also shows your shares at the close and your P&L that day (the
  formula is in §7.7). Today's row uses the live price and says "so far".
- **Trading days** come from the `^NSEI` calendar in the daily cache.
- **Chart:** reuses `TimeChart`. "Today" uses the 1-minute bars and the other ranges use daily closes.

### 7.5 Savings account (M7)

- **One account.** Add money in amounts of ₹1 to ₹100 crore, as many times as you like. Take money out, up to
  the available balance.
- **Shows:** the balance, the amount blocked for waiting orders, and what's available (balance minus blocked).
- **History:** newest first, in pages.
  - Each line gives the date and time, what happened, the amount (+ or −) and the balance after.
  - What happened reads: "Added", "Taken out", "Bought 10 RELIANCE", "Sold 10 RELIANCE" or "Charges, order
    #12".
- **Money flow:** buys take money from the account and sells put money back. Charges are separate lines.
- **Storage:** a ledger of entries that are never edited. The balance is their sum, and a check keeps it at
  or above zero.

### 7.6 Orders and the practice broker (M7)

**Interface (Kite-shaped).** The broker interface has `place_order`, `cancel_order`, `orders`, `positions`,
`holdings` and `margins`. It is async and typed with Pydantic, and uses Kite's field names and values:

- exchange `NSE` and `tradingsymbol`;
- `transaction_type`: BUY or SELL;
- `product`: CNC (Delivery) or MIS (Intraday);
- `order_type`: MARKET, LIMIT or SL-M;
- `price`, `trigger_price` and `quantity`;
- status: OPEN, TRIGGER PENDING, COMPLETE, CANCELLED or REJECTED.

The UI shows statuses in plain words: Waiting, Waiting for trigger, Done, Cancelled, and Rejected with the
reason. The practice broker, `plugins/brokers/paper.py` (`is_real_money = False`), implements the interface on
Postgres.

**Order ticket:**

```
┌─────────────────────────────────────┐
│ Buy RELIANCE · ₹1,284.50 (delayed)  │
│ ( Delivery | Intraday )             │
│   Delivery: keep the shares as long as you like.        │
│   Intraday: the app sells them at 3:20 pm today.        │
│ Shares  [ 10 ]                      │
│ ( Market | Limit | Stop-loss* )     │   *Stop-loss only when selling
│ Price   [ 1,280.00 ]  (Limit only)  │
│ Cost ≈ ₹12,845 · Charges ≈ ₹14.23   │
│ Available in Savings ₹4,52,300      │
│ [ Buy 10 shares ]                   │
└─────────────────────────────────────┘
```

**Rules** (a "fresh price" is a 1-minute bar from today's session, from a fetch less than 3 minutes old):

| Case | What happens |
|---|---|
| Market order, market open, fresh price | Fills at once at the latest price |
| Limit buy at L | Fills when a new bar's low ≤ L: at L, or at the bar's open if that is lower. If the latest price already meets L when placed, it fills at once at the latest price |
| Limit sell at L | Fills when a new bar's high ≥ L: at L, or at the bar's open if that is higher. If the latest price already meets L when placed, it fills at once |
| Stop-loss (sell only, to protect shares you hold), trigger T | Sells when a new bar's low ≤ T: at T, or at the bar's open if it opened below T |
| "New bar" | A bar later than the latest bar the app had when the order was placed. This works across restarts |
| No fresh price (stale, or a holiday) | Nothing fills. Orders keep waiting |
| A problem found while placing the order (not enough money or shares, a bad price, the market rule below) | The ticket shows it in plain words and no order is created. "Rejected" is only for an order that fails later, at its fill |
| Placed outside market hours (evenings, weekends, holidays) | Waits and is checked from the next session's first bar. A market order fills at that bar's open |
| Still waiting after the session | Cancelled after the last check (15:35 IST): "Cancelled at market close". A day with no trading (no bars, such as a holiday) doesn't count as its session, so the order waits for the next one |
| Intraday square-off | At 15:20 IST (a setting, 15:00 to 15:25), each intraday position is sold at the latest price from today's session, even if that price is older than 3 minutes, so nothing intraday is held overnight. It's tagged "Auto square-off", and waiting intraday orders are cancelled |
| Intraday after square-off | Between the square-off time and 15:30, an intraday order is refused: "Intraday has closed for today. Choose Delivery, or place it after 3:30 pm for tomorrow." After 15:30 it waits for the next session |
| Money for a buy | Available ≥ shares × price + estimated charges. The price is the limit price, or the latest price for a market order. A waiting buy blocks that amount. If the real cost at the fill is more than available plus that block: Rejected, "Not enough money at the fill price" |
| Shares for a sell | You need free shares in that product: those held, less those already in waiting sells. Delivery sells holdings; Intraday sells today's intraday position |
| Inputs | 1 to 1,00,000 whole shares. Limit and trigger prices must be above 0, have at most 2 decimals, and be within 20% of the latest price. A stop's trigger must be below the latest price |
| Cancel | Any waiting order can be cancelled |
| Fills | No slippage and no partial fills. The help says real fills can be worse |

**Charges (Zerodha-style, NSE, per executed order).** Checked against zerodha.com/charges on 20 Dec 2026.
They match the vendored pack (Zerodha's list as of Oct 2026), except NSE's transaction charge, which is now
0.00307% (the pack has 0.00297%):

| Charge | Delivery (CNC) | Intraday (MIS) |
|---|---|---|
| Brokerage | ₹0 | 0.03% or ₹20, whichever is lower |
| STT | 0.1% on buy and sell | 0.025% on sell |
| Exchange (NSE) | 0.00307% | 0.00307% |
| SEBI | ₹10 per crore | ₹10 per crore |
| Stamp duty | 0.015% on buy | 0.003% on buy |
| GST | 18% of brokerage + exchange + SEBI | same |
| DP charge | ₹15.34 per stock, on each day you sell (GST included) | none |

The total is rounded to paise, and the ticket shows it before you place the order. There is no auto
square-off fee.

**Holdings:** each holding keeps its shares and the total cost of its buys. It stores the total, not a rounded
average, and keeps charges apart. A sale's realised P&L is the money it brought in minus the matching share of
the cost.

### 7.7 Portfolio and P&L (M7)

- **Summary:** first row: Invested, Current value, P&L (₹ and %), and Today's P&L (₹ and %). Second row:
  Realised from sales, Charges paid, and Overall (all time, after charges). Savings available is shown under
  it.
- **Holdings list:** symbol, shares, average cost, latest price, current value, P&L (₹ and %), and today's
  change.
- **Intraday list:** the same columns, plus "Sells at 3:20 pm".
- **Square-off time** is set in More → Trading settings.
- **One formula for a stock's P&L on a day:** (value at the day's end + money from that day's sells) − (value
  at the previous close + money spent on that day's buys). Fill prices exclude charges. Today uses the live
  price; past days use closing prices.
- **Day-by-day P&L page:** the last 30 trading days, each with the date, the P&L that day and the total value
  at the close, plus a small bar chart (gains up, losses down).
- **Overall** = realised + unrealised − charges, which equals the account's total value minus net money added.
  A test pins this identity.

### 7.8 Removing Backtests (M6)

Remove the `backtest` module, its routes, its tables (`backtest_runs` and `backtest_periods`), its web pages
and its tab, its client functions, and its lines in the docs and in `CLAUDE.md`. A migration drops the
tables, which deletes the saved backtest results. Strategies keep `hold_days`, which the Strategies page
shows.

### 7.9 API outline

Money in JSON is integer paise, in fields named `*_paise`.

- **M6:**
  - `GET /api/stocks/search?q=`
  - `GET /api/stocks/{symbol}`: quote, day and 52-week range, and chart points for `range=1d|1m|6m|1y`
  - `GET /api/stocks/{symbol}/days?limit=`
  - `GET /api/quotes?symbols=`
  - `GET /api/market/session`: status, the time of the prices, and the Nifty 50 quote
  - watchlist routes: `GET` and `POST /api/watchlists`; `PATCH` and `DELETE /api/watchlists/{id}`;
    `POST /api/watchlists/{id}/items`; `DELETE /api/watchlists/{id}/items/{symbol}`
  - the `/api/backtests*` routes are removed
- **M7:**
  - `GET /api/savings`, `GET /api/savings/entries`, `POST /api/savings/add`, `POST /api/savings/take-out`
  - `POST /api/orders/preview` (cost, charges, available, and errors in plain words), `POST /api/orders`,
    `GET /api/orders`, `POST /api/orders/{id}/cancel`
  - `GET /api/portfolio`, `GET /api/portfolio/days`
  - `GET` and `PUT /api/trading/settings` (the square-off time)

### 7.10 Tables

- **M6:** `watchlists`, `watchlist_items`, `quotes` and `intraday_bars`. The backtest tables are dropped.
- **M7:** `savings_entries` (the ledger), `orders` (fills are recorded on the order), `holdings` (by symbol and
  product: shares, total cost, realised P&L) and `trading_settings`.

## 8. Testing

- **API:** test first, against real Postgres (testcontainers).
  - Tests use a fake data source with made-up 1-minute and daily bars, and a clock injected for session
    times. There are no network calls, except one opt-in `-m network` test for Yahoo's 1-minute bars, like the
    existing one.
  - Tests that must exist:
    - each fill rule in §7.6, including openings that gap past the price;
    - an order placed outside market hours fills from the next session's first bar;
    - cancellation at the close, and the intraday square-off;
    - stale prices don't fill anything;
    - blocked money and blocked shares;
    - two orders placed at the same moment can't overspend (a concurrent test);
    - a pinned charges example for delivery and one for intraday;
    - the day P&L formula on a day with both buys and sells, and the identity in §7.7;
    - limits on adding and taking out money;
    - watchlist limits, and search;
    - the prices job picks the right stocks and skips overlapping runs;
    - the Backtests routes return 404 and the migration drops their tables.
- **Web:**
  - Vitest page tests with fixtures, for every new page and for the layout at phone and computer sizes.
  - Playwright on the iPhone viewport: search, add to watchlist, open the stock page, buy (M7), and see the
    purchase in Portfolio.
  - One new Playwright smoke test at computer size, for the side-by-side layout.
  - The API is mocked, as now.

## 9. Milestones

Each milestone gets its own plan in `docs/plans/`, its own branch and its own PR.

- **M6, Watchlists and prices** (§7.1–7.4 without your P&L, §7.8): the new layout, the Nifty 500 search, delayed
  prices, watchlists, the stock page, and removing Backtests.
- **M7, Savings and mock trading** (§7.5–7.7, and your P&L on the stock page): the savings account, the
  practice broker and orders, Buy and Sell everywhere, Portfolio, and day-by-day P&L.

## 10. Changes to other docs (made in the milestones)

- **`phase0_design.md`:**
  - §9 gains lines for M6 and M7. Phase 1 becomes M6 and M7, with sign-in still required before any deploy.
  - §3's "no intraday or real-time data" and "no orders" now describe Phase 0 only.
  - §5.1's plan to move the old paper broker is replaced by §6 here.
- **`CLAUDE.md`:**
  - Remove the Backtests rule and its commands, and add the new commands.
  - The NRI rule becomes: "Practice trades may be intraday. Real orders (Phase 2) for an NRI account are
    delivery (CNC) only."
  - The money rule (paise, never floats) now applies.

## 11. Known limits (shown in the app's help)

- Prices are free and delayed, a minute or more behind, and can miss a minute.
- Splits, bonuses and dividends don't change your holdings. After a split, that stock's P&L is wrong until
  you sell it.
- Fills are idealised: no slippage and no partial fills.

## 12. Phase 2 (not built now)

- A Kite broker plugin implementing the same interface, behind the separate real-money switch, which is never
  the default. For real trades, Kite's funds replace the Savings account.
- Live prices from Kite Connect (a paid plan) as a second data source plugin. Kite also requires a registered
  static IP for orders sent through its API, according to the old project's notes.
- Sign-in before any deploy.
- For an NRI account, real orders are delivery only.

## 13. Calls made by Claude (owner to check)

1. **One Savings account.** Buys and sells use it directly, with no separate trading balance.
2. **The Nifty 500** is the stock list. Strategies keep screening the Nifty 50.
3. **No borrowing and no short selling.** Intraday is buy first, then sell.
4. **Intraday positions are sold at 3:20 pm.** This is a setting from 3:00 to 3:25 pm.
5. **Stop-loss is for selling only.**
6. **Orders placed outside market hours** wait for the next session. Orders still waiting at the close are
   cancelled.
7. **Limit and trigger prices** must be within 20% of the latest price, to catch typing mistakes.
8. **Up to 10 watchlists** of 50 stocks each.
9. **The app keeps its dark theme.** Only the layout becomes broker-like.
10. **Day trader moves under More** and keeps its own separate paper account.
11. **Removing Backtests deletes** the saved backtest results.
12. **The phone opens on Watchlist** and the computer on Portfolio.
13. **Charges follow Zerodha's published rates**, including the DP charge, but not the auto square-off fee.
14. **Fills have no slippage and are never partial.**
15. **P&L on holdings excludes charges**, as brokers show it. The summary shows charges and the overall figure
    after charges.

## 14. Left to the builder

- Route paths, how components are split, API route names and response shapes, within §7.9.
- Search ranking, page sizes, and chart styling within the existing colour tokens (AA contrast).
- How money changes are serialised: a row lock or an advisory lock.
- The order of tasks within each milestone.
