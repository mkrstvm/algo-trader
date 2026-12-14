import { api, type RunListItem, type StartRequest } from "@algo-trader/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";

import { statusLabel } from "../backtest";
import { QueryState, errorMessage } from "../components/QueryState";
import { Button, Notice, Page, Section, Tag } from "../components/ui";
import { day, pct, share } from "../format";
import { POLL_MS } from "../useRefresh";

/** Poll while anything is running, so a run started elsewhere (or before a reload) finishes here. */
function useBacktests() {
  return useQuery({
    queryKey: ["backtests"],
    queryFn: api.getBacktests,
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? POLL_MS : false),
  });
}

export default function BacktestsPage() {
  const runs = useBacktests();
  return (
    <Page
      title="Backtests"
      subtitle="Replay a strategy month by month over past prices, against the Nifty 50."
    >
      <StartForm />
      <Section title="Runs">
        <QueryState query={runs}>
          {(list) =>
            list.length ? (
              <ul aria-label="Backtests" className="space-y-2">
                {list.map((run) => (
                  <RunItem key={run.id} run={run} />
                ))}
              </ul>
            ) : (
              <p className="text-sm text-mist">No backtests yet.</p>
            )
          }
        </QueryState>
      </Section>
    </Page>
  );
}

function headline(run: RunListItem): string | null {
  const h = run.headline;
  if (!h) return null;
  return `${h.periods} periods, hit rate ${share(h.hit_rate)}, ${pct(h.avg_excess_return)} a period vs Nifty`;
}

function RunItem({ run }: { run: RunListItem }) {
  const line = run.status === "failed" ? run.error : headline(run);
  return (
    <li>
      <Link
        to="/backtests/$backtestId"
        params={{ backtestId: String(run.id) }}
        className="block space-y-1 rounded-md bg-slate px-4 py-3 hover:bg-rule/60"
      >
        <span className="flex items-baseline justify-between gap-3">
          <span className="truncate font-semibold">{run.strategy_name}</span>
          <Tag>{statusLabel(run.status)}</Tag>
        </span>
        <span className="block text-xs text-mist">
          {day(run.start)} to {day(run.end)}
        </span>
        {line ? <span className="block text-sm">{line}</span> : null}
      </Link>
    </li>
  );
}

function StartForm() {
  const queryClient = useQueryClient();
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.getStrategies });
  const [strategyId, setStrategyId] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const begin = useMutation({
    mutationFn: (req: StartRequest) => api.startBacktest(req),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["backtests"] }),
  });

  const chosen = strategyId || strategies.data?.[0]?.id || "";

  function submit(event: FormEvent) {
    event.preventDefault();
    const req: StartRequest = { strategy_id: chosen };
    if (start) req.start = start;
    if (end) req.end = end;
    begin.mutate(req);
  }

  const field = "block min-h-11 w-full rounded-md border border-rule bg-ink px-3";
  return (
    <Section title="New backtest">
      <form onSubmit={submit} noValidate className="space-y-4">
        <label className="block space-y-1 text-sm">
          <span className="block text-mist">Strategy</span>
          <select value={chosen} onChange={(e) => setStrategyId(e.target.value)} className={field}>
            {(strategies.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-4">
          <label className="block space-y-1 text-sm">
            <span className="block text-mist">Start date (optional)</span>
            <input
              type="date"
              value={start}
              onChange={(e) => setStart(e.target.value)}
              className={field}
            />
          </label>
          <label className="block space-y-1 text-sm">
            <span className="block text-mist">End date (optional)</span>
            <input
              type="date"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
              className={field}
            />
          </label>
        </div>
        <p className="text-xs text-mist">
          Without dates it covers the last 3 years for short-term strategies and 4 years for
          long-term ones, up to the latest prices.
        </p>
        {begin.isError ? (
          <div role="alert">
            <Notice tone="warn">{errorMessage(begin.error)}</Notice>
          </div>
        ) : null}
        <Button type="submit" disabled={begin.isPending || !chosen}>
          {begin.isPending ? "Starting…" : "Start backtest"}
        </Button>
      </form>
    </Section>
  );
}
