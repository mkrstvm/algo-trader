import type { QuoteOut, StockHit, WatchlistOut } from "@algo-trader/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { createAppRouter } from "./router";

/** A reply: a body for 200, or a Status. A function is called per request. */
type Reply = unknown;
/** What a handler learns about the request: `:name` path segments, and the URL. */
export type Req = { params: Record<string, string>; url: URL };
type Handler = Reply | ((body: unknown, req: Req) => Reply);
export type Routes = Record<string, Handler>;

/** Params if `pattern` ("DELETE /api/watchlists/:id") matches `key`, else null. */
function match(pattern: string, key: string): Record<string, string> | null {
  const [pm, pp = ""] = pattern.split(" ");
  const [km, kp = ""] = key.split(" ");
  if (pm !== km) return null;
  const ps = pp.split("/");
  const ks = kp.split("/");
  if (ps.length !== ks.length) return null;
  const params: Record<string, string> = {};
  for (const [i, part] of ps.entries()) {
    const got = ks[i] ?? "";
    if (part.startsWith(":")) params[part.slice(1)] = decodeURIComponent(got);
    else if (part !== got) return null;
  }
  return params;
}

/** A response with this status; any other value from a handler is a 200 body. */
export class Status {
  constructor(
    readonly status: number,
    readonly body: unknown,
  ) {}
}

/**
 * Stub fetch with "METHOD /path" → handler. A path may have `:name` segments; an exact key wins.
 * Query strings are ignored when matching (handlers can read `req.url`). Unknown routes answer
 * 404, so a missing stub shows up as a visible error, not a hang.
 */
export function stubApi(routes: Routes) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const key = `${init?.method ?? "GET"} ${url.pathname}`;
    let handler = routes[key];
    let params: Record<string, string> = {};
    if (handler === undefined) {
      for (const [pattern, h] of Object.entries(routes)) {
        const found = pattern.includes(":") ? match(pattern, key) : null;
        if (found) {
          handler = h;
          params = found;
          break;
        }
      }
    }
    if (handler === undefined) {
      return new Response(JSON.stringify({ detail: `No stub for ${key}` }), { status: 404 });
    }
    const body = init?.body ? (JSON.parse(String(init.body)) as unknown) : undefined;
    const reply =
      typeof handler === "function"
        ? (handler as (b: unknown, r: Req) => Reply)(body, { params, url })
        : handler;
    const [status, payload] = reply instanceof Status ? [reply.status, reply.body] : [200, reply];
    if (status === 204) return new Response(null, { status });
    return new Response(JSON.stringify(payload), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** Render the whole app (layout and routes) at `path`. */
export function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createAppRouter(createMemoryHistory({ initialEntries: [path] }));
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { router, client };
}

/** Pretend the screen is a computer's (at least 1024 px wide) or a phone's. */
export function setWide(wide: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: wide,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }));
}

export const FULL_LIST = "This list is full (50 stocks). Remove one first, or use another list.";

/**
 * The watchlists API in memory, as the real one behaves (a GET with no lists makes "My
 * watchlist"), plus quotes and search. Set `state.full` to refuse adds as a full list would.
 */
export function fakeWatchlists(
  initial: WatchlistOut[],
  quotes: QuoteOut[] = [],
  hits: StockHit[] = [],
) {
  const state = {
    lists: structuredClone(initial),
    nextId: Math.max(0, ...initial.map((l) => l.id)) + 1,
    full: false,
  };
  const names = new Map<string, string>([
    ...hits.map((h): [string, string] => [h.symbol, h.name]),
    ...quotes.map((q): [string, string] => [q.symbol, q.name]),
  ]);
  const noSuchList = new Status(404, { detail: "No such watchlist." });
  const find = (id: string | undefined) => state.lists.find((l) => l.id === Number(id));
  const routes: Routes = {
    "GET /api/watchlists": () => {
      if (!state.lists.length)
        state.lists.push({ id: state.nextId++, name: "My watchlist", items: [] });
      return state.lists;
    },
    "POST /api/watchlists": (body: unknown) => {
      const name = (body as { name: string }).name.trim();
      if (state.lists.some((l) => l.name.toLowerCase() === name.toLowerCase())) {
        return new Status(409, { detail: `You already have a list called "${name}".` });
      }
      const list = { id: state.nextId++, name, items: [] };
      state.lists.push(list);
      return new Status(201, list);
    },
    "PATCH /api/watchlists/:id": (body: unknown, { params }: Req) => {
      const list = find(params.id);
      if (!list) return noSuchList;
      list.name = (body as { name: string }).name.trim();
      return list;
    },
    "DELETE /api/watchlists/:id": (_body: unknown, { params }: Req) => {
      if (!find(params.id)) return noSuchList;
      state.lists = state.lists.filter((l) => l.id !== Number(params.id));
      return new Status(204, null);
    },
    "POST /api/watchlists/:id/items": (body: unknown, { params }: Req) => {
      const list = find(params.id);
      if (!list) return noSuchList;
      const symbol = (body as { symbol: string }).symbol;
      if (list.items.some((i) => i.symbol === symbol)) return list;
      if (state.full) return new Status(409, { detail: FULL_LIST });
      list.items.push({ symbol, name: names.get(symbol) ?? symbol });
      return new Status(201, list);
    },
    "DELETE /api/watchlists/:id/items/:symbol": (_body: unknown, { params }: Req) => {
      const list = find(params.id);
      if (!list) return noSuchList;
      list.items = list.items.filter((i) => i.symbol !== params.symbol);
      return list;
    },
    "GET /api/quotes": (_body: unknown, { url }: Req) =>
      (url.searchParams.get("symbols") ?? "")
        .split(",")
        .filter(Boolean)
        .map(
          (s): QuoteOut =>
            quotes.find((q) => q.symbol === s) ?? {
              symbol: s,
              name: names.get(s) ?? s,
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
            },
        ),
    "GET /api/stocks/search": () => hits,
  };
  return { routes, state };
}
