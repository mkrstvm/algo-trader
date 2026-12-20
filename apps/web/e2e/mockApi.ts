import type { Page } from "@playwright/test";

import type { QuoteOut, WatchlistOut } from "@algo-trader/api-client";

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
  openSession,
  relianceDays,
  relianceQuote,
  relianceStock,
  tcsQuote,
} from "../src/marketFixtures";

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

/** Mock every /api call. The watchlist lives in memory, per test, starting with RELIANCE. */
export async function mockApi(page: Page) {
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
      return json((url.searchParams.get("q") ?? "").toLowerCase().startsWith("ab") ? [abbHit] : []);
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
