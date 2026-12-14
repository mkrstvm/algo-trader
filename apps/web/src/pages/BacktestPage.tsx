import { api, type BacktestOut, type PeriodOut } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";

import { statusLabel, type CurvePoint, type Summary } from "../backtest";
import { SERIES_COLOURS } from "../components/chartColours";
import { LazyTimeChart as TimeChart } from "../components/LazyTimeChart";
import { QueryState } from "../components/QueryState";
import { Change, Notice, Page, Section, Stat } from "../components/ui";
import { day, num, pct, share } from "../format";
import { POLL_MS } from "../useRefresh";

const SERIES = [
  { key: "picks", label: "Picks", colour: SERIES_COLOURS[0] },
  { key: "nifty", label: "Nifty 50", colour: SERIES_COLOURS[1] },
] as const;

export default function BacktestPage() {
  const { backtestId } = useParams({ from: "/backtests/$backtestId" });
  const run = useQuery({
    queryKey: ["backtest", backtestId],
    queryFn: () => api.getBacktest(Number(backtestId)),
    refetchInterval: (q) => (q.state.data?.status === "running" ? POLL_MS : false),
  });
  return (
    <QueryState query={run}>
      {(data) => (
        <Page
          title={data.strategy_name}
          subtitle={`${day(data.start)} to ${day(data.end)}, rebalanced ${data.rebalance}`}
        >
          <Body run={data} />
          <Link
            to="/backtests"
            className="inline-flex min-h-11 items-center text-sm text-marigold underline-offset-2 hover:underline"
          >
            All backtests
          </Link>
        </Page>
      )}
    </QueryState>
  );
}

function Body({ run }: { run: BacktestOut }) {
  if (run.status === "running") {
    return (
      <div role="status">
        <Notice>This backtest is running. This page updates by itself.</Notice>
      </div>
    );
  }
  if (run.status === "failed") {
    return (
      <div role="alert">
        <Notice tone="warn">{`The backtest failed: ${run.error ?? "no reason given"}`}</Notice>
      </div>
    );
  }
  const summary = run.summary as Summary | null;
  if (!summary) return <Notice>This backtest has no results.</Notice>;
  return (
    <>
      <Results summary={summary} />
      <Notice tone="warn">
        <ul className="list-disc space-y-1 pl-4">
          {run.caveats.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
      </Notice>
      <Section title="Picks against the Nifty 50">
        <TimeChart
          rows={summary.curve}
          series={[...SERIES]}
          format={(v) => num(v, 1)}
          summary={curveSummary(summary.curve)}
          tableLabel="Growth of 100"
        />
      </Section>
      <Periods periods={run.periods} />
      <Params params={run.params} />
    </>
  );
}

function curveSummary(curve: CurvePoint[]): string {
  const first = curve[0];
  const last = curve.at(-1);
  if (!first || !last) return "No closed periods to chart.";
  return (
    `Starting from 100 on ${day(first.date)}, the picks ended at ${num(last.picks, 1)} ` +
    `and the Nifty 50 at ${num(last.nifty, 1)} on ${day(last.date)}.`
  );
}

function leftOut(s: Summary): string | undefined {
  const parts = [
    s.open_periods ? `${s.open_periods} open` : null,
    s.cash_periods ? `${s.cash_periods} in cash` : null,
  ].filter(Boolean);
  return parts.length ? `${parts.join(" and ")} left out` : undefined;
}

function Results({ summary: s }: { summary: Summary }) {
  return (
    <Section title="Results">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label="Periods" value={s.periods} hint={leftOut(s)} />
        <Stat label="Hit rate" value={share(s.hit_rate)} hint="Periods that beat the Nifty" />
        <Stat label="Average return" value={<Change value={s.avg_pick_return} />} />
        <Stat label="Average vs Nifty" value={<Change value={s.avg_excess_return} />} />
        <Stat
          label="Worst period"
          value={<Change value={s.worst_period?.pick_return} />}
          hint={s.worst_period ? day(s.worst_period.as_of) : undefined}
        />
        <Stat
          label="Total"
          value={<Change value={s.total_pick_return} />}
          hint={`Nifty ${pct(s.total_benchmark_return)}`}
        />
      </div>
    </Section>
  );
}

function ret(value: number | null | undefined, empty = "–") {
  return value == null ? empty : <Change value={value} />;
}

function Periods({ periods }: { periods: PeriodOut[] }) {
  return (
    <Section title="Periods">
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label="Periods">
          <thead className="text-xs text-mist">
            <tr className="border-b border-rule">
              <th scope="col" className="py-2 pr-3 text-left font-normal">
                Date
              </th>
              <th scope="col" className="py-2 pr-3 text-left font-normal">
                Picks
              </th>
              <th scope="col" className="py-2 pr-3 text-right font-normal">
                Return
              </th>
              <th scope="col" className="py-2 pr-3 text-right font-normal">
                Nifty
              </th>
              <th scope="col" className="hidden py-2 text-left font-normal sm:table-cell">
                Status
              </th>
            </tr>
          </thead>
          <tbody>
            {periods.map((p) => (
              <tr key={p.as_of} className="border-b border-rule align-top last:border-0">
                <th scope="row" className="py-2 pr-3 text-left font-normal whitespace-nowrap">
                  {day(p.as_of)}
                </th>
                <td className="py-2 pr-3 text-xs text-mist">
                  {p.picks.length
                    ? p.picks.map((x) => String(x.symbol).replace(/\.NS$/, "")).join(", ")
                    : "None"}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">
                  {ret(p.pick_return, statusLabel(p.status))}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">{ret(p.benchmark_return)}</td>
                <td className="hidden py-2 sm:table-cell">{statusLabel(p.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-mist">
        Open periods end after the latest prices, and cash periods had no picks. Neither counts in
        the averages.
      </p>
    </Section>
  );
}

function Params({ params }: { params: Record<string, unknown> }) {
  const entries = Object.entries(params);
  if (!entries.length) return null;
  return (
    <details className="text-sm">
      <summary className="flex min-h-11 cursor-pointer items-center text-mist">
        Parameters used
      </summary>
      <table className="w-full" aria-label="Parameters used">
        <tbody>
          {entries.map(([k, v]) => (
            <tr key={k} className="border-b border-rule last:border-0">
              <th scope="row" className="py-1.5 pr-4 text-left font-normal text-mist">
                {k}
              </th>
              <td className="py-1.5 text-right tabular-nums">{String(v)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
