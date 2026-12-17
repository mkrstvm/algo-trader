import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { createAppRouter } from "./router";

describe("layout", () => {
  it("has five tabs, marks the current one, and shows the disclaimer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    ); // pages stay loading
    const router = createAppRouter(createMemoryHistory({ initialEntries: ["/plugins"] }));
    render(
      <QueryClientProvider client={new QueryClient()}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((l) => l.textContent)).toEqual([
      "Today",
      "Strategies",
      "Backtests",
      "Day trader",
      "Plugins",
    ]);
    expect(within(nav).getByRole("link", { name: "Plugins" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("link", { name: "Today" })).not.toHaveAttribute("aria-current");
    expect(screen.getByText(/Experiment, not investment advice/)).toBeInTheDocument();
  });
});
