import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { idleStatus } from "../fixtures";
import { stubApi } from "../test-utils";
import HealthPage from "./HealthPage";

function renderWithFetch(fetchImpl: typeof fetch) {
  vi.stubGlobal("fetch", fetchImpl);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <HealthPage />
    </QueryClientProvider>,
  );
}

const json = (status: number, body: unknown) =>
  vi.fn(async () => new Response(JSON.stringify(body), { status })) as unknown as typeof fetch;

describe("HealthPage", () => {
  it('shows "API OK · Database OK" when healthy', async () => {
    renderWithFetch(json(200, { status: "ok", database: "ok" }));
    expect(await screen.findByText("API OK · Database OK")).toBeInTheDocument();
  });

  it('shows "Database unreachable" on 503', async () => {
    renderWithFetch(json(503, { status: "error", database: "unreachable" }));
    expect(await screen.findByText("Database unreachable")).toBeInTheDocument();
  });

  it('shows "API unreachable" when the request fails', async () => {
    renderWithFetch(vi.fn(async () => Promise.reject(new TypeError("network"))) as typeof fetch);
    expect(await screen.findByText("API unreachable")).toBeInTheDocument();
  });

  it('shows "API unreachable" on an unexpected status', async () => {
    renderWithFetch(json(502, { detail: "bad gateway" }));
    expect(await screen.findByText("API unreachable")).toBeInTheDocument();
  });

  it("shows the prices job: last fetch, last error and next try", async () => {
    stubApi({
      "GET /api/health": { status: "ok", database: "ok" },
      "GET /api/market/status": {
        ...idleStatus,
        prices: {
          last_run_at: "2026-12-18T06:14:00Z",
          last_success_at: "2026-12-18T06:12:00Z",
          last_error: "NoPrices: No prices came back from Yahoo.",
          symbols: 12,
          retry_at: "2026-12-18T06:18:00Z",
        },
      },
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <HealthPage />
      </QueryClientProvider>,
    );
    const prices = await screen.findByRole("region", { name: "Prices" });
    expect(prices).toHaveTextContent("Last fetched 11:42 am (12 stocks)");
    expect(prices).toHaveTextContent("Last error: NoPrices: No prices came back from Yahoo.");
    expect(prices).toHaveTextContent("Next try at 11:48 am");
  });
});
