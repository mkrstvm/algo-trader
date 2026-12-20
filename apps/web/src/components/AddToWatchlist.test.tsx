import type { WatchlistOut } from "@algo-trader/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { oneList, twoLists } from "../marketFixtures";
import { Status, stubApi } from "../test-utils";
import { AddToWatchlist } from "./AddToWatchlist";

function renderButton(symbol = "RELIANCE") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <AddToWatchlist symbol={symbol} />
    </QueryClientProvider>,
  );
}

const reliance = { symbol: "RELIANCE", name: "Reliance Industries Ltd." };

/** A stubbed watchlists API that remembers changes. */
function listsApi(start: WatchlistOut[], postStatus?: Status) {
  let lists = structuredClone(start);
  const posts: unknown[] = [];
  const fetchMock = stubApi({
    "GET /api/watchlists": () => lists,
    "POST /api/watchlists/1/items": (body: unknown) => {
      posts.push(body);
      if (postStatus) return postStatus;
      lists = lists.map((l) => (l.id === 1 ? { ...l, items: [...l.items, reliance] } : l));
      return new Status(201, lists[0]);
    },
    "POST /api/watchlists/2/items": (body: unknown) => {
      posts.push(body);
      lists = lists.map((l) => (l.id === 2 ? { ...l, items: [...l.items, reliance] } : l));
      return new Status(201, lists[1]);
    },
    "DELETE /api/watchlists/1/items/RELIANCE": () => {
      lists = lists.map((l) =>
        l.id === 1 ? { ...l, items: l.items.filter((i) => i.symbol !== "RELIANCE") } : l,
      );
      return lists[0];
    },
  });
  return { fetchMock, posts };
}

describe("AddToWatchlist", () => {
  it("adds to the only list", async () => {
    const { posts } = listsApi(oneList);
    renderButton();
    await userEvent.click(
      await screen.findByRole("button", { name: "Add to watchlist (RELIANCE)" }),
    );
    expect(await screen.findByText("In watchlist ✓")).toBeInTheDocument();
    expect(posts).toEqual([{ symbol: "RELIANCE" }]);
    await userEvent.click(
      screen.getByRole("button", { name: "Remove RELIANCE from My watchlist" }),
    );
    expect(
      await screen.findByRole("button", { name: "Add to watchlist (RELIANCE)" }),
    ).toBeInTheDocument();
  });

  it("chooses among several lists", async () => {
    const { fetchMock } = listsApi(twoLists);
    renderButton();
    const toggle = await screen.findByRole("button", { name: "In 1 list (RELIANCE)" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    const group = screen.getByRole("group", { name: "Watchlists for RELIANCE" });
    expect(within(group).getByRole("checkbox", { name: "My watchlist" })).toBeChecked();
    await userEvent.click(within(group).getByRole("checkbox", { name: "Banks" }));
    expect(
      await screen.findByRole("button", { name: "In 2 lists (RELIANCE)" }),
    ).toBeInTheDocument();
    await userEvent.click(within(group).getByRole("checkbox", { name: "My watchlist" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (c) => String(c[0]) === "/api/watchlists/1/items/RELIANCE" && c[1]?.method === "DELETE",
        ),
      ).toBe(true),
    );
    expect(await screen.findByRole("button", { name: "In 1 list (RELIANCE)" })).toBeInTheDocument();
  });

  it("shows a full list's message", async () => {
    const full = "This list is full (50 stocks). Remove one first, or use another list.";
    listsApi(oneList, new Status(409, { detail: full }));
    renderButton();
    await userEvent.click(
      await screen.findByRole("button", { name: "Add to watchlist (RELIANCE)" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(full);
  });
});
