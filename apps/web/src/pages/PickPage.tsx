import { api, type BarOut, type PickOut } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";

import { AddToWatchlist } from "../components/AddToWatchlist";
import { QueryState } from "../components/QueryState";
import { SERIES_COLOURS } from "../components/chartColours";
import { LazyTimeChart as TimeChart } from "../components/LazyTimeChart";
import { Notice, Page, QualityNotice, ScoreBar, Section, Stat } from "../components/ui";
import { changeWords, day, inr, num, pct } from "../format";
import { nseSymbol } from "../symbols";

const percent = (v: number) => `${num(v, 1)}%`;

/** Labels and formats for the metrics strategies return; unknown keys fall back to the key. */
const METRICS: Record<string, [string, (v: number) => string]> = {
  close: ["Close", inr],
  sma_fast: ["Fast average (adjusted)", inr],
  sma_slow: ["Slow average (adjusted)", inr],
  above_sma_slow_pct: ["Above the slow average", percent],
  rsi: ["RSI", (v) => num(v, 1)],
  dip_from_high_pct: ["Dip from high", percent],
  trend_pct: ["Trend strength", percent],
  up_from_low_pct: ["Up from low", percent],
  cagr_pct: ["Yearly growth (CAGR)", percent],
  off_high_pct: ["Below its high", percent],
  return_3m_pct: ["3-month return", (v) => pct(v / 100)],
  above_low_pct: ["Above its low", percent],
  volatility_pct: ["Volatility (yearly)", percent],
};

function metricRow(key: string, value: number): [string, string] {
  const known = METRICS[key];
  if (known) return [known[0], known[1](value)];
  return [key.replaceAll("_", " "), num(value, 2)];
}

function versus(close: number, average: number | null | undefined, label: string): string | null {
  if (average == null) return null;
  const gap = close / average - 1;
  return `${percent(Math.abs(gap) * 100)} ${gap >= 0 ? "above" : "below"} its ${label}`;
}

/** The chart's text summary: where adjusted close started and ended, and versus its averages. */
export function priceSummary(bars: BarOut[]): string {
  const first = bars[0];
  const last = bars.at(-1);
  if (!first || !last) return "No price history for this stock.";
  const change = last.adj_close / first.adj_close - 1;
  let text =
    `Adjusted close went from ${inr(first.adj_close)} on ${day(first.date)} ` +
    `to ${inr(last.adj_close)} on ${day(last.date)}, ${changeWords(change)}.`;
  const gaps = [
    versus(last.adj_close, last.sma50, "50-day average"),
    versus(last.adj_close, last.sma200, "200-day average"),
  ].filter((g): g is string => g !== null);
  if (gaps.length) text += ` It ended ${gaps.join(" and ")}.`;
  return text;
}

const SERIES = [
  { key: "adj_close", label: "Adjusted close", colour: SERIES_COLOURS[0] },
  { key: "sma50", label: "50-day average", colour: SERIES_COLOURS[1] },
  { key: "sma200", label: "200-day average", colour: SERIES_COLOURS[2] },
] as const satisfies { key: keyof BarOut; label: string; colour: string }[];

export default function PickPage() {
  const { runId, symbol } = useParams({ from: "/runs/$runId/$symbol" });
  const run = useQuery({ queryKey: ["run", runId], queryFn: () => api.getRun(Number(runId)) });

  return (
    <QueryState query={run}>
      {(data) => {
        const pick = data.picks.find((p) => p.symbol === symbol);
        if (!pick) {
          return (
            <Page title={symbol}>
              <Notice>{`${symbol} isn't one of this run's picks.`}</Notice>
              <BackLink />
            </Page>
          );
        }
        const nse = nseSymbol(pick.symbol);
        return (
          <Page
            title={pick.name}
            subtitle={`${pick.symbol}, picked by ${data.strategy.name} on ${day(data.as_of)}`}
            actions={<AddToWatchlist symbol={nse} />}
          >
            <div className="grid grid-cols-3 gap-3">
              <Stat label="Price" value={inr(pick.price)} hint="Last close" />
              <Stat label="Rank" value={`${pick.rank} of ${data.picks.length}`} />
              <Stat label="Score" value={<ScoreBar score={pick.score} />} />
            </div>
            <Link
              to="/stocks/$symbol"
              params={{ symbol: nse }}
              className="inline-flex min-h-11 items-center text-sm text-marigold underline-offset-2 hover:underline"
            >
              Live price and day by day
            </Link>
            <QualityNotice strategyId={data.strategy.id} />
            <Section title="Why it was picked">
              <ul className="list-disc space-y-1 pl-5">
                {pick.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            </Section>
            <Metrics pick={pick} />
            <Section title="Past year">
              <PriceChart symbol={pick.symbol} />
            </Section>
            <BackLink />
          </Page>
        );
      }}
    </QueryState>
  );
}

function Metrics({ pick }: { pick: PickOut }) {
  return (
    <Section title="Metrics">
      <table className="w-full text-sm" aria-label="Metrics">
        <tbody>
          {Object.entries(pick.metrics).map(([key, value]) => {
            const [label, shown] = metricRow(key, value);
            return (
              <tr key={key} className="border-b border-rule last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-mist">
                  {label}
                </th>
                <td className="py-2 text-right tabular-nums">{shown}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Section>
  );
}

function PriceChart({ symbol }: { symbol: string }) {
  const bars = useQuery({ queryKey: ["bars", symbol], queryFn: () => api.getBars(symbol) });
  return (
    <QueryState query={bars}>
      {(data) => (
        <TimeChart
          rows={data.bars}
          series={[...SERIES]}
          format={inr}
          summary={priceSummary(data.bars)}
          tableLabel={`${data.name}: daily prices`}
        />
      )}
    </QueryState>
  );
}

function BackLink() {
  return (
    <Link
      to="/picks"
      className="inline-flex min-h-11 items-center text-sm text-marigold underline-offset-2 hover:underline"
    >
      Back to Today
    </Link>
  );
}
