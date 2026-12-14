import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { createAppRouter } from "./router";

/** A reply: a body for 200, or [status, body]. A function is called per request. */
type Reply = unknown;
type Handler = Reply | ((body: unknown) => Reply);
export type Routes = Record<string, Handler>;

/** A response with this status; any other value from a handler is a 200 body. */
export class Status {
  constructor(
    readonly status: number,
    readonly body: unknown,
  ) {}
}

/**
 * Stub fetch with "METHOD /path" → handler. Query strings are ignored when matching.
 * Unknown routes answer 404, so a missing stub shows up as a visible error, not a hang.
 */
export function stubApi(routes: Routes) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const key = `${init?.method ?? "GET"} ${url.pathname}`;
    const handler = routes[key];
    if (handler === undefined) {
      return new Response(JSON.stringify({ detail: `No stub for ${key}` }), { status: 404 });
    }
    const body = init?.body ? (JSON.parse(String(init.body)) as unknown) : undefined;
    const reply =
      typeof handler === "function" ? (handler as (b: unknown) => Reply)(body) : handler;
    const [status, payload] = reply instanceof Status ? [reply.status, reply.body] : [200, reply];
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
