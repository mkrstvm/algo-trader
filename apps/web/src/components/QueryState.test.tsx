import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "@algo-trader/api-client";

import { QueryState } from "./QueryState";

function Probe({ fn }: { fn: () => Promise<string> }) {
  const q = useQuery({ queryKey: ["probe"], queryFn: fn });
  return <QueryState query={q}>{(data) => <p>Got {data}</p>}</QueryState>;
}

function renderProbe(fn: () => Promise<string>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <Probe fn={fn} />
    </QueryClientProvider>,
  );
}

describe("QueryState", () => {
  it("shows a loading state, then the data", async () => {
    renderProbe(async () => "ok");
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
    expect(await screen.findByText("Got ok")).toBeInTheDocument();
  });

  it("shows a plain error with Retry when the API is unreachable", async () => {
    const fn = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValue("back");
    renderProbe(fn);
    expect(await screen.findByText("Can't reach the API. Is it running?")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Got back")).toBeInTheDocument();
  });

  it("shows the API's own message for an API error", async () => {
    renderProbe(async () => {
      throw new ApiError(500, "Something went wrong. Try again.");
    });
    expect(await screen.findByText("Something went wrong. Try again.")).toBeInTheDocument();
  });
});
