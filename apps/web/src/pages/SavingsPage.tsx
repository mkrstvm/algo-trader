import { api, type Balance, type SavingsEntry } from "@algo-trader/api-client";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { QueryState, errorMessage } from "../components/QueryState";
import { Button, Page, Section, Stat } from "../components/ui";
import { dayTime, paise, rupeesToPaise, signedPaise } from "../format";

const QUICK = [
  { label: "₹10,000", paise: 1_000_000 },
  { label: "₹1,00,000", paise: 10_000_000 },
  { label: "₹10,00,000", paise: 100_000_000 },
] as const;

const BAD_AMOUNT = "Enter an amount like 1,280.50.";

export default function SavingsPage() {
  const savings = useQuery({ queryKey: ["savings"], queryFn: api.getSavings });
  return (
    <Page
      title="Savings"
      subtitle="Practice money. Buying uses it, selling and adding put it back."
    >
      <QueryState query={savings}>
        {(b) => (
          <>
            <Tiles balance={b} />
            <Move />
          </>
        )}
      </QueryState>
      <History />
    </Page>
  );
}

function Tiles({ balance }: { balance: Balance }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      <Stat label="Balance" value={paise(balance.balance_paise)} />
      <Stat label="Blocked for waiting orders" value={paise(balance.blocked_paise)} />
      <Stat label="Available" value={paise(balance.available_paise)} />
    </div>
  );
}

/** Add and take-out forms, and the quick-add buttons. One error line for all of them. */
function Move() {
  const client = useQueryClient();
  const [add, setAdd] = useState("");
  const [out, setOut] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const done = (b: Balance) => {
    client.setQueryData(["savings"], b);
    void client.invalidateQueries({ queryKey: ["savings-entries"] });
    setProblem(null);
  };
  const failed = (e: unknown) => setProblem(errorMessage(e));
  const adding = useMutation({
    mutationFn: (p: number) => api.addMoney(p),
    onSuccess: (b) => {
      done(b);
      setAdd("");
    },
    onError: failed,
  });
  const taking = useMutation({
    mutationFn: (p: number) => api.takeOut(p),
    onSuccess: (b) => {
      done(b);
      setOut("");
    },
    onError: failed,
  });
  const submit = (text: string, run: (p: number) => void) => (e: FormEvent) => {
    e.preventDefault();
    const p = rupeesToPaise(text);
    if (p === null) setProblem(BAD_AMOUNT);
    else run(p);
  };
  const field = "min-h-11 w-full rounded-md border border-rule bg-slate px-3 text-sm tabular-nums";
  return (
    <Section title="Add or take out money">
      <div className="flex flex-wrap gap-2">
        {QUICK.map((q) => (
          <Button
            key={q.label}
            variant="quiet"
            disabled={adding.isPending}
            onClick={() => adding.mutate(q.paise)}
          >
            Add {q.label}
          </Button>
        ))}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <form onSubmit={submit(add, (p) => adding.mutate(p))} className="flex items-end gap-2">
          <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs text-mist">
            Amount
            <input
              inputMode="decimal"
              placeholder="₹1,000.00"
              value={add}
              onChange={(e) => setAdd(e.target.value)}
              className={field}
            />
          </label>
          <Button type="submit" disabled={adding.isPending}>
            Add money
          </Button>
        </form>
        <form onSubmit={submit(out, (p) => taking.mutate(p))} className="flex items-end gap-2">
          <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs text-mist">
            Amount to take out
            <input
              inputMode="decimal"
              placeholder="₹1,000.00"
              value={out}
              onChange={(e) => setOut(e.target.value)}
              className={field}
            />
          </label>
          <Button type="submit" variant="quiet" disabled={taking.isPending}>
            Take out
          </Button>
        </form>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-loss">
          {problem}
        </p>
      ) : null}
    </Section>
  );
}

function History() {
  const entries = useInfiniteQuery({
    queryKey: ["savings-entries"],
    initialPageParam: undefined as number | undefined,
    queryFn: ({ pageParam }) => api.getSavingsEntries(pageParam),
    getNextPageParam: (last) => last.next_before_id ?? undefined,
  });
  const rows = entries.data?.pages.flatMap((p) => p.entries) ?? [];
  return (
    <Section title="History">
      {entries.isPending ? (
        <p role="status" className="animate-pulse text-sm text-mist">
          Loading…
        </p>
      ) : entries.isError ? (
        <div role="alert" className="space-y-3 rounded-md bg-slate px-4 py-4">
          <p>{errorMessage(entries.error)}</p>
          <Button variant="quiet" onClick={() => void entries.refetch()}>
            Retry
          </Button>
        </div>
      ) : rows.length === 0 ? (
        <p className="text-sm text-mist">Nothing here yet. Add practice money to start.</p>
      ) : (
        <>
          <HistoryTable rows={rows} />
          {entries.hasNextPage ? (
            <Button
              variant="quiet"
              disabled={entries.isFetchingNextPage}
              onClick={() => void entries.fetchNextPage()}
            >
              Show older
            </Button>
          ) : null}
        </>
      )}
    </Section>
  );
}

function HistoryTable({ rows }: { rows: SavingsEntry[] }) {
  return (
    <div className="overflow-x-auto rounded-md border border-rule">
      <table className="w-full text-right text-sm tabular-nums" aria-label="History">
        <thead className="bg-slate text-xs text-mist">
          <tr>
            <th scope="col" className="px-3 py-2 text-left font-normal">
              Date and time
            </th>
            <th scope="col" className="px-3 py-2 text-left font-normal">
              What happened
            </th>
            <th scope="col" className="px-3 py-2 font-normal">
              Amount
            </th>
            <th scope="col" className="px-3 py-2 font-normal">
              Balance after
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-t border-rule">
              <td className="px-3 py-2 text-left">{dayTime(r.at)}</td>
              <td className="px-3 py-2 text-left">{r.words}</td>
              <td className={`px-3 py-2 ${r.amount_paise < 0 ? "text-loss" : "text-gain"}`}>
                {signedPaise(r.amount_paise)}
              </td>
              <td className="px-3 py-2">{paise(r.balance_paise)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
