import { api, type WatchlistOut } from "@algo-trader/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";

import { errorMessage } from "./QueryState";
import { Button } from "./ui";

type Change = { list: WatchlistOut; add: boolean };

/** Add a stock to a watchlist, or take it off. With several lists, one checkbox per list. */
export function AddToWatchlist({ symbol }: { symbol: string }) {
  const client = useQueryClient();
  const lists = useQuery({ queryKey: ["watchlists"], queryFn: api.getWatchlists });
  const [open, setOpen] = useState(false);
  const groupId = useId();
  const change = useMutation({
    mutationFn: ({ list, add }: Change) =>
      add ? api.addToWatchlist(list.id, symbol) : api.removeFromWatchlist(list.id, symbol),
    onSuccess: (updated) =>
      client.setQueryData<WatchlistOut[]>(["watchlists"], (old) =>
        old?.map((l) => (l.id === updated.id ? updated : l)),
      ),
    onSettled: () => client.invalidateQueries({ queryKey: ["watchlists"] }),
  });

  if (lists.isError) return <p className="text-sm text-mist">Watchlists unavailable</p>;
  const all = lists.data ?? [];
  const holding = all.filter((l) => l.items.some((i) => i.symbol === symbol));
  const busy = lists.isPending || change.isPending;
  const error = change.isError ? (
    <p role="alert" className="text-sm text-loss">
      {errorMessage(change.error)}
    </p>
  ) : null;

  const only = all.length === 1 ? all[0] : undefined;
  if (only || lists.isPending) {
    const inIt = only !== undefined && holding.length === 1;
    return (
      <div className="flex flex-wrap items-center gap-2">
        {inIt ? (
          <>
            <span className="text-sm text-gain">In watchlist ✓</span>
            <Button
              variant="quiet"
              disabled={busy}
              onClick={() => change.mutate({ list: only, add: false })}
            >
              Remove <span className="sr-only">{`${symbol} from ${only.name}`}</span>
            </Button>
          </>
        ) : (
          <Button disabled={busy} onClick={() => only && change.mutate({ list: only, add: true })}>
            Add to watchlist <span className="sr-only">({symbol})</span>
          </Button>
        )}
        {error}
      </div>
    );
  }

  const count = holding.length;
  return (
    <div className="relative">
      <Button
        variant={count ? "quiet" : "primary"}
        aria-expanded={open}
        aria-controls={groupId}
        onClick={() => setOpen((o) => !o)}
      >
        {count ? `In ${count} ${count === 1 ? "list" : "lists"}` : "Add to watchlist"}{" "}
        <span className="sr-only">({symbol})</span>
      </Button>
      {open ? (
        <div
          id={groupId}
          role="group"
          aria-label={`Watchlists for ${symbol}`}
          className="absolute right-0 z-20 mt-2 w-64 space-y-1 rounded-md border border-rule bg-ink p-2 shadow-lg"
        >
          {all.map((list) => {
            const checked = holding.includes(list);
            return (
              <label
                key={list.id}
                className="flex min-h-11 cursor-pointer items-center gap-3 rounded px-2 hover:bg-slate"
              >
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-marigold"
                  checked={checked}
                  disabled={change.isPending}
                  onChange={() => change.mutate({ list, add: !checked })}
                />
                <span className="text-sm">{list.name}</span>
              </label>
            );
          })}
          {error}
        </div>
      ) : (
        error
      )}
    </div>
  );
}
