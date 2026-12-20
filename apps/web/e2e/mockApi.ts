import type { Page } from "@playwright/test";

import type {
  EntriesPage,
  OrderIn,
  OrderOut,
  PortfolioRow,
  QuoteOut,
  SavingsEntry,
  WatchlistOut,
} from "@algo-trader/api-client";

import { daytraderSkills, emptyState, runOf } from "../src/daytraderFixtures";
import {
  barsFor,
  idleStatus,
  pullbackRun,
  pullbackStrategy,
  qualityStrategy,
  today,
} from "../src/fixtures";
import {
  abbHit,
  abbQuote,
  relianceHit,
  openSession,
  relianceDays,
  relianceQuote,
  relianceStock,
  tcsQuote,
} from "../src/marketFixtures";
import { pnlDays } from "../src/tradingFixtures";

// A long report line, to prove the report wraps instead of scrolling sideways.
export const clockRun = runOf({
  id: 3,
  stdout:
    "IST 2026-12-17 19:33 (Thursday): NSE closed, after the close.\n" +
    "Close: CAS stocks (with F&O contracts) trade continuously to 15:15, then the closing auction 15:15-15:35; non-CAS stocks trade to 15:30.\n",
});

// A long name and a 6-digit price, to prove nothing scrolls sideways on a 393 px screen.
export const longPick = {
  ...(pullbackRun.picks[1] as (typeof pullbackRun.picks)[number]),
  rank: 3,
  symbol: "LONGNAME.NS",
  name: "Very Long Industrial Holdings and Infrastructure Development Corporation Ltd.",
  price: 125000.5,
};
export const run = { ...pullbackRun, picks: [...pullbackRun.picks, longPick] };
const screens = { ...today, screens: [run, ...today.screens.slice(1)] };

const QUOTES = new Map<string, QuoteOut>(
  [relianceQuote, tcsQuote, abbQuote].map((q) => [q.symbol, q]),
);
const NAMES = new Map<string, string>([
  ["RELIANCE", "Reliance Industries Ltd."],
  ["TCS", "Tata Consultancy Services Ltd."],
  ["ABB", "ABB India Ltd."],
  ["ALPHA", "Alpha Industries"],
  ["BETA", "Beta Holdings"],
]);

function quoteFor(symbol: string): QuoteOut {
  return (
    QUOTES.get(symbol) ?? {
      symbol,
      name: NAMES.get(symbol) ?? symbol,
      price: null,
      prev_close: null,
      change: null,
      change_pct: null,
      open: null,
      high: null,
      low: null,
      volume: null,
      kind: "none",
      as_of: null,
      close_date: null,
    }
  );
}

/** Practice money, orders and holdings, in memory, per test. Every order fills at once. */
function makeBroker() {
  let balance = 0;
  let nextEntry = 1;
  let nextOrder = 1;
  const entries: SavingsEntry[] = [];
  const orders: OrderOut[] = [];
  const held = new Map<string, { shares: number; cost: number }>();
  const now = () => "2026-12-18T06:12:00Z";
  const pricePaise = (symbol: string) => Math.round((quoteFor(symbol).price ?? 100) * 100);
  const post = (kind: string, words: string, amount: number) => {
    balance += amount;
    entries.unshift({
      id: nextEntry++,
      at: now(),
      kind,
      words,
      amount_paise: amount,
      balance_paise: balance,
      order_id: null,
    });
  };
  const charges = (value: number) => Math.ceil(value * 0.0012);
  const row = (symbol: string, h: { shares: number; cost: number }): PortfolioRow => {
    const price = pricePaise(symbol);
    const value = h.shares * price;
    return {
      tradingsymbol: symbol,
      name: NAMES.get(symbol) ?? symbol,
      product: "CNC",
      shares: h.shares,
      avg_paise: Math.round(h.cost / h.shares),
      price_paise: price,
      value_paise: value,
      cost_paise: h.cost,
      pnl_paise: value - h.cost,
      pnl_pct: (value - h.cost) / h.cost,
      today_pnl_paise: 0,
      day_change_pct: quoteFor(symbol).change_pct,
    };
  };
  return {
    balance: () => ({ balance_paise: balance, blocked_paise: 0, available_paise: balance }),
    add: (paise: number) => post("added", "Added", paise),
    entries: (): EntriesPage => ({ entries, next_before_id: null }),
    preview: (o: OrderIn) => {
      const price = pricePaise(o.tradingsymbol);
      const value = o.quantity * price;
      const fee = charges(value);
      const short = o.transaction_type === "BUY" && value + fee > balance;
      return {
        price_paise: price,
        value_paise: value,
        charges_paise: fee,
        total_paise: value + fee,
        available_paise: balance,
        free_shares: held.get(o.tradingsymbol)?.shares ?? 0,
        note: short ? "" : `Fills now at about ${(price / 100).toFixed(2)}.`,
        errors: short ? ["Not enough money. Add money in Savings."] : [],
      };
    },
    place: (o: OrderIn): OrderOut => {
      const price = pricePaise(o.tradingsymbol);
      const value = o.quantity * price;
      const fee = charges(value);
      const id = nextOrder++;
      const h = held.get(o.tradingsymbol) ?? { shares: 0, cost: 0 };
      if (o.transaction_type === "BUY") {
        post("buy", `Bought ${o.quantity} ${o.tradingsymbol}`, -value);
        h.shares += o.quantity;
        h.cost += value;
      } else {
        post("sell", `Sold ${o.quantity} ${o.tradingsymbol}`, value);
        h.cost -= Math.round((h.cost * o.quantity) / h.shares);
        h.shares -= o.quantity;
      }
      post("charges", `Charges, order #${id}`, -fee);
      held.set(o.tradingsymbol, h);
      const out: OrderOut = {
        order_id: id,
        tradingsymbol: o.tradingsymbol,
        name: NAMES.get(o.tradingsymbol) ?? o.tradingsymbol,
        exchange: "NSE",
        transaction_type: o.transaction_type,
        product: o.product,
        order_type: o.order_type,
        quantity: o.quantity,
        price_paise: null,
        trigger_price_paise: null,
        status: "COMPLETE",
        status_message: null,
        tag: null,
        placed_at: now(),
        average_price_paise: price,
        filled_at: now(),
        charges_paise: fee,
        blocked_paise: 0,
      };
      orders.unshift(out);
      return out;
    },
    orders: () => orders,
    portfolio: () => {
      const rows = [...held].filter(([, h]) => h.shares > 0).map(([s, h]) => row(s, h));
      const invested = rows.reduce((a, r) => a + r.cost_paise, 0);
      const current = rows.reduce((a, r) => a + r.value_paise, 0);
      const paid = orders.reduce((a, o) => a + (o.charges_paise ?? 0), 0);
      return {
        summary: {
          invested_paise: invested,
          current_paise: current,
          pnl_paise: current - invested,
          pnl_pct: invested ? (current - invested) / invested : null,
          today_pnl_paise: 0,
          today_pct: null,
          realised_paise: 0,
          charges_paise: paid,
          overall_paise: current - invested - paid,
          available_paise: balance,
        },
        holdings: rows,
        intraday: [],
      };
    },
    position: (symbol: string) => {
      const h = held.get(symbol);
      const r = h && h.shares > 0 ? row(symbol, h) : null;
      return {
        tradingsymbol: symbol,
        name: NAMES.get(symbol) ?? symbol,
        shares: r?.shares ?? 0,
        cost_paise: r?.cost_paise ?? 0,
        avg_paise: r?.avg_paise ?? null,
        price_paise: r?.price_paise ?? null,
        value_paise: r?.value_paise ?? 0,
        pnl_paise: r?.pnl_paise ?? 0,
        pnl_pct: r?.pnl_pct ?? null,
        today_pnl_paise: 0,
        days: [],
      };
    },
  };
}

/** Mock every /api call. The watchlist lives in memory, per test, starting with RELIANCE. */
export async function mockApi(page: Page) {
  const broker = makeBroker();
  let lists: WatchlistOut[] = [
    {
      id: 1,
      name: "My watchlist",
      items: [{ symbol: "RELIANCE", name: "Reliance Industries Ltd." }],
    },
  ];
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = decodeURIComponent(url.pathname);
    const key = `${req.method()} ${path}`;
    const json = (body: unknown, status = 200) => route.fulfill({ status, json: body });

    if (key === "GET /api/screens/today") return json(screens);
    if (key === `GET /api/screens/runs/${run.run_id}`) return json(run);
    if (key === "POST /api/screens/run") return json(run);
    if (key === "GET /api/strategies") return json([pullbackStrategy, qualityStrategy]);
    if (key === "GET /api/market/status") return json(idleStatus);
    if (key === "GET /api/market/session") return json(openSession);
    if (path.startsWith("/api/market/bars/")) {
      return json(barsFor(path.split("/").at(-1) ?? "", "Alpha Industries"));
    }
    if (key === "GET /api/plugins") {
      return json({
        data_sources: [{ id: "yahoo", name: "Yahoo Finance" }],
        strategies: [pullbackStrategy, qualityStrategy].map(({ id, name }) => ({ id, name })),
        brokers: [],
      });
    }
    if (key === "GET /api/daytrader/skills") return json(daytraderSkills);
    if (key === "GET /api/daytrader/state") return json(emptyState);
    if (key === "GET /api/daytrader/runs") return json([]);
    if (key === "POST /api/daytrader/runs") return json({ id: 3, status: "running" }, 202);
    if (key === "GET /api/daytrader/runs/3") return json(clockRun);

    // Stocks and prices.
    if (key === "GET /api/stocks/search") {
      const q = (url.searchParams.get("q") ?? "").toLowerCase();
      return json(q.startsWith("ab") ? [abbHit] : q.startsWith("rel") ? [relianceHit] : []);
    }
    if (key === "GET /api/quotes") {
      return json((url.searchParams.get("symbols") ?? "").split(",").filter(Boolean).map(quoteFor));
    }
    const stock = /^GET \/api\/stocks\/([^/]+)(\/days)?$/.exec(key);
    if (stock) {
      const symbol = stock[1] ?? "";
      if (stock[2]) return json(relianceDays);
      return json(
        relianceStock((url.searchParams.get("range") ?? "1m") as "1d" | "1m" | "6m" | "1y", {
          symbol,
          name: NAMES.get(symbol) ?? symbol,
          quote: quoteFor(symbol),
        }),
      );
    }

    // Savings, orders and the portfolio.
    if (key === "GET /api/savings") return json(broker.balance());
    if (key === "GET /api/savings/entries") return json(broker.entries());
    if (key === "POST /api/savings/add") {
      broker.add((req.postDataJSON() as { amount_paise: number }).amount_paise);
      return json(broker.balance());
    }
    if (key === "POST /api/orders/preview") return json(broker.preview(req.postDataJSON()));
    if (key === "POST /api/orders") return json(broker.place(req.postDataJSON()), 201);
    if (key === "GET /api/orders") return json(broker.orders());
    if (key === "GET /api/portfolio") return json(broker.portfolio());
    if (key === "GET /api/portfolio/days") return json(pnlDays);
    const position = /^GET \/api\/portfolio\/stocks\/(.+)$/.exec(key);
    if (position) return json(broker.position(position[1] ?? ""));
    if (key === "GET /api/trading/settings") return json({ squareoff_at: "15:20" });

    // Watchlists.
    if (key === "GET /api/watchlists") return json(lists);
    const items = /^(POST|DELETE) \/api\/watchlists\/(\d+)\/items(?:\/(.+))?$/.exec(key);
    if (items) {
      const id = Number(items[2]);
      const symbol =
        items[1] === "POST" ? (req.postDataJSON() as { symbol: string }).symbol : (items[3] ?? "");
      lists = lists.map((l) =>
        l.id !== id
          ? l
          : {
              ...l,
              items:
                items[1] === "POST"
                  ? [
                      ...l.items.filter((i) => i.symbol !== symbol),
                      { symbol, name: NAMES.get(symbol) ?? symbol },
                    ]
                  : l.items.filter((i) => i.symbol !== symbol),
            },
      );
      return json(
        lists.find((l) => l.id === id),
        items[1] === "POST" ? 201 : 200,
      );
    }
    return json({ detail: `No mock for ${key}` }, 404);
  });
}
