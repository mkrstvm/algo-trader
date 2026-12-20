import { api, type QuoteOut, type WatchlistOut } from "@algo-trader/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";

import { price } from "../format";
import { asOfText, useQuotes } from "../market";
import { useIsWide } from "../useIsWide";
import { useDebounced } from "../useDebounced";
import { PriceChange } from "./PriceChange";
import { QueryState, errorMessage } from "./QueryState";
import { Button } from "./ui";

export const EMPTY_LIST =
  "Your watchlist is empty. Search above to add stocks, or add them from Strategies.";

const LISTS = ["watchlists"];

/** Your watchlists: pick one, search to add stocks, see their delayed prices, edit the list. */
export function WatchlistPanel() {
  const lists = useQuery({ queryKey: LISTS, queryFn: api.getWatchlists });
  const [shownId, setShownId] = useState<number | null>(null);
  return (
    <QueryState query={lists}>
      {(all) => {
        // The list on screen falls back to the first, e.g. after it is deleted.
        const shown = all.find((l) => l.id === shownId) ?? all[0];
        if (!shown) return <p className="text-sm text-mist">Making your first watchlist…</p>;
        return <ListView key={shown.id} lists={all} shown={shown} onShow={setShownId} />;
      }}
    </QueryState>
  );
}

/** The newest price among the list's quotes, for the "as of" line. */
function newest(quotes: QuoteOut[]): QuoteOut | undefined {
  const by = (key: (q: QuoteOut) => string | null) =>
    quotes.filter((q) => key(q)).sort((a, b) => (key(b) ?? "").localeCompare(key(a) ?? ""))[0];
  return (
    by((q) => (q.kind === "minute" ? q.as_of : null)) ??
    by((q) => (q.kind === "close" ? q.close_date : null))
  );
}

function ListView({
  lists,
  shown,
  onShow,
}: {
  lists: WatchlistOut[];
  shown: WatchlistOut;
  onShow: (id: number | null) => void;
}) {
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<"new" | "rename" | null>(null);
  const [confirming, setConfirming] = useState(false);
  const quotes = useQuotes(shown.items.map((i) => i.symbol));

  const replace = (updated: WatchlistOut) =>
    client.setQueryData<WatchlistOut[]>(LISTS, (old) =>
      old?.map((l) => (l.id === updated.id ? updated : l)),
    );
  const refetch = () => client.invalidateQueries({ queryKey: LISTS });

  const add = useMutation({
    mutationFn: (symbol: string) => api.addToWatchlist(shown.id, symbol),
    onSuccess: replace,
    onSettled: refetch,
  });
  const remove = useMutation({
    mutationFn: (symbol: string) => api.removeFromWatchlist(shown.id, symbol),
    onSuccess: replace,
    onSettled: refetch,
  });
  const create = useMutation({
    mutationFn: (name: string) => api.createWatchlist(name),
    onSuccess: (list) => {
      client.setQueryData<WatchlistOut[]>(LISTS, (old) => [...(old ?? []), list]);
      onShow(list.id);
    },
    onSettled: refetch,
  });
  const rename = useMutation({
    mutationFn: (name: string) => api.renameWatchlist(shown.id, name),
    onSuccess: (list) => {
      replace(list);
      setForm(null);
    },
    onSettled: refetch,
  });
  const drop = useMutation({
    mutationFn: () => api.deleteWatchlist(shown.id),
    onSuccess: () => {
      client.setQueryData<WatchlistOut[]>(LISTS, (old) => old?.filter((l) => l.id !== shown.id));
      onShow(null);
    },
    onSettled: refetch,
  });
  const failed = [add, remove, create, rename, drop].find((m) => m.isError);

  const bySymbol = new Map((quotes.data ?? []).map((q) => [q.symbol, q]));
  const latest = newest(quotes.data ?? []);
  const count = shown.items.length;
  const wide = useIsWide();

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {lists.length > 1 ? (
          <select
            aria-label="Watchlist"
            value={shown.id}
            onChange={(e) => onShow(Number(e.target.value))}
            className="min-h-11 min-w-0 flex-1 rounded-md border border-rule bg-slate px-3 text-sm"
          >
            {lists.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </select>
        ) : (
          <h2 className="font-serif text-xl">{shown.name}</h2>
        )}
        <div className="flex gap-2">
          <Button variant="quiet" onClick={() => setForm(form === "new" ? null : "new")}>
            New list
          </Button>
          <Button
            variant="quiet"
            aria-pressed={editing}
            onClick={() => {
              setEditing((e) => !e);
              setConfirming(false);
              setForm(null);
            }}
          >
            {editing ? "Done" : "Edit"}
          </Button>
        </div>
      </div>

      {form === "new" ? (
        <NameForm
          initial=""
          busy={create.isPending}
          onSave={(name) => create.mutate(name)}
          onCancel={() => setForm(null)}
        />
      ) : null}

      {editing ? (
        <div className="space-y-3 rounded-md border border-rule p-3">
          {form === "rename" ? (
            <NameForm
              initial={shown.name}
              busy={rename.isPending}
              onSave={(name) => rename.mutate(name)}
              onCancel={() => setForm(null)}
            />
          ) : confirming ? (
            <div className="space-y-2">
              <p className="text-sm">
                {count
                  ? `Delete ${shown.name}? This removes its ${count} ${count === 1 ? "stock" : "stocks"}.`
                  : `Delete ${shown.name}?`}
              </p>
              <div className="flex gap-2">
                <Button disabled={drop.isPending} onClick={() => drop.mutate()}>
                  Delete
                </Button>
                <Button variant="quiet" onClick={() => setConfirming(false)}>
                  Keep
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              <Button variant="quiet" onClick={() => setForm("rename")}>
                Rename list
              </Button>
              <Button variant="quiet" onClick={() => setConfirming(true)}>
                Delete list
              </Button>
            </div>
          )}
        </div>
      ) : null}

      <Search list={shown} adding={add.isPending} onAdd={(symbol) => add.mutate(symbol)} />

      {failed ? (
        <p role="alert" className="text-sm text-loss">
          {errorMessage(failed.error)}
        </p>
      ) : null}

      {count === 0 ? (
        <p className="text-sm text-mist">{EMPTY_LIST}</p>
      ) : (
        <ul aria-label="Stocks in this watchlist" className="divide-y divide-rule">
          {shown.items.map((item) => {
            const q = bySymbol.get(item.symbol);
            return (
              <li key={item.symbol} className="group flex items-center gap-2">
                <Link
                  to="/stocks/$symbol"
                  params={{ symbol: item.symbol }}
                  className="flex min-h-14 min-w-0 flex-1 items-center justify-between gap-3 py-2 hover:bg-slate/60"
                >
                  <span className="min-w-0">
                    <span className="block font-semibold">{item.symbol}</span>
                    <span className="block truncate text-xs text-mist">{item.name}</span>
                  </span>
                  <span className="shrink-0 text-right">
                    <span className="block tabular-nums">{price(q?.price)}</span>
                    <PriceChange change={q?.change} changePct={q?.change_pct} className="text-xs" />
                  </span>
                </Link>
                {wide && !editing
                  ? (["buy", "sell"] as const).map((side) => (
                      <Link
                        key={side}
                        to="/stocks/$symbol"
                        params={{ symbol: item.symbol }}
                        search={{ trade: side }}
                        className="inline-flex min-h-11 items-center rounded-md border border-rule px-3 text-sm opacity-0 hover:border-mist focus:opacity-100 group-focus-within:opacity-100 group-hover:opacity-100"
                      >
                        {side === "buy" ? "Buy" : "Sell"}{" "}
                        <span className="sr-only">{item.symbol}</span>
                      </Link>
                    ))
                  : null}
                {editing ? (
                  <Button
                    variant="quiet"
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(item.symbol)}
                  >
                    Remove <span className="sr-only">{item.symbol}</span>
                  </Button>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
      {latest ? <p className="text-xs text-mist">{asOfText(latest)}</p> : null}
    </div>
  );
}

function NameForm({
  initial,
  busy,
  onSave,
  onCancel,
}: {
  initial: string;
  busy: boolean;
  onSave: (name: string) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSave(name);
  };
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
      <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs text-mist">
        List name
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={40}
          required
          className="min-h-11 rounded-md border border-rule bg-slate px-3 text-sm text-paper"
        />
      </label>
      <Button type="submit" disabled={busy}>
        Save
      </Button>
      <Button variant="quiet" onClick={onCancel}>
        Cancel
      </Button>
    </form>
  );
}

function Search({
  list,
  adding,
  onAdd,
}: {
  list: WatchlistOut;
  adding: boolean;
  onAdd: (symbol: string) => void;
}) {
  const [text, setText] = useState("");
  const q = useDebounced(text.trim(), 250);
  const hits = useQuery({
    queryKey: ["search", q],
    queryFn: () => api.searchStocks(q),
    enabled: q.length > 0,
  });
  const inList = new Set(list.items.map((i) => i.symbol));
  return (
    <div className="space-y-2">
      <input
        type="search"
        aria-label="Search stocks to add"
        placeholder="Search Nifty 500 stocks to add"
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="min-h-11 w-full rounded-md border border-rule bg-slate px-3 text-sm"
      />
      {q && hits.data ? (
        hits.data.length ? (
          <ul aria-label="Search results" className="space-y-1">
            {hits.data.map((h) => (
              <li key={h.symbol} className="flex items-center justify-between gap-2">
                <Link
                  to="/stocks/$symbol"
                  params={{ symbol: h.symbol }}
                  className="flex min-h-11 min-w-0 flex-1 flex-col justify-center hover:underline"
                >
                  <span className="text-sm font-semibold">{h.symbol}</span>
                  <span className="truncate text-xs text-mist">{h.name}</span>
                </Link>
                {inList.has(h.symbol) ? (
                  <Button variant="quiet" disabled>
                    Added ✓
                  </Button>
                ) : (
                  <Button disabled={adding} onClick={() => onAdd(h.symbol)}>
                    Add <span className="sr-only">{`${h.symbol} to ${list.name}`}</span>
                  </Button>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-mist">{`No Nifty 500 stock matches "${q}".`}</p>
        )
      ) : null}
    </div>
  );
}
