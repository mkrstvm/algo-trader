import {
  api,
  type DayRow,
  type PositionDay,
  type StockOut,
  type StockRange,
} from "@algo-trader/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useParams, useSearch } from "@tanstack/react-router";
import { useId, useState } from "react";

import { AddToWatchlist } from "../components/AddToWatchlist";
import { LazyTimeChart as TimeChart } from "../components/LazyTimeChart";
import { OrderTicket } from "../components/OrderTicket";
import { PriceChange } from "../components/PriceChange";
import { QueryState } from "../components/QueryState";
import { SERIES_COLOURS } from "../components/chartColours";
import { Button, Notice, Page, Section, Stat } from "../components/ui";
import {
  changeWords,
  day,
  paise,
  pct,
  pct2f,
  price,
  signedInr,
  signedPaise,
  time,
} from "../format";
import { asOfText, usePriceInterval } from "../market";

const RANGES: { value: StockRange; label: string }[] = [
  { value: "1d", label: "Today" },
  { value: "1m", label: "1M" },
  { value: "6m", label: "6M" },
  { value: "1y", label: "1Y" },
];

const SERIES = [{ key: "close", label: "Close", colour: SERIES_COLOURS[0] }] as const;

const FEW_DAYS = 30;
const MANY_DAYS = 250;

/** The chart's text summary: where the close started and ended, and the change. */
export function closeSummary(stock: StockOut): string {
  const first = stock.points[0];
  const last = stock.points.at(-1);
  if (!first || !last) {
    return stock.range === "1d" ? "No prices yet for the latest session." : "No price history.";
  }
  const when =
    stock.range === "1d" ? (t: string) => `at ${time(t)}` : (t: string) => `on ${day(t)}`;
  return (
    `Close went from ${price(first.close)} ${when(first.t)} to ${price(last.close)} ` +
    `${when(last.t)}, ${changeWords(last.close / first.close - 1)}.`
  );
}

export default function StockPage() {
  const { symbol } = useParams({ from: "/stocks/$symbol" });
  const [range, setRange] = useState<StockRange>("1m");
  const { trade: asked } = useSearch({ from: "/stocks/$symbol" });
  const [trade, setTrade] = useState<"BUY" | "SELL" | null>(
    asked === "buy" ? "BUY" : asked === "sell" ? "SELL" : null,
  );
  const interval = usePriceInterval();
  const position = useQuery({
    queryKey: ["position", symbol],
    queryFn: () => api.getStockPosition(symbol),
  });
  const held = (position.data?.shares ?? 0) > 0;
  const stock = useQuery({
    queryKey: ["stock", symbol, range],
    queryFn: () => api.getStock(symbol, range),
    refetchInterval: interval,
    placeholderData: keepPreviousData,
  });

  return (
    <QueryState query={stock}>
      {(data) => (
        <Page
          title={data.symbol}
          subtitle={data.name}
          actions={
            <>
              <Button onClick={() => setTrade("BUY")}>Buy</Button>
              {held ? (
                <Button variant="quiet" onClick={() => setTrade("SELL")}>
                  Sell
                </Button>
              ) : null}
              <AddToWatchlist symbol={data.symbol} />
            </>
          }
        >
          <PriceBlock stock={data} />
          {trade ? (
            <OrderTicket
              key={trade}
              symbol={data.symbol}
              side={trade}
              onClose={() => setTrade(null)}
            />
          ) : null}
          <Section title="Chart">
            <RangePicker value={range} onChange={setRange} />
            {data.history_loading && data.range !== "1d" ? (
              <Notice>Loading price history…</Notice>
            ) : (
              <TimeChart
                rows={data.points.map((p) => ({ date: p.t, close: p.close }))}
                series={[...SERIES]}
                format={price}
                summary={closeSummary(data)}
                tableLabel={`${data.symbol}: ${data.range === "1d" ? "today's prices" : "daily closes"}`}
                axis={data.range === "1d" ? "minutes" : "days"}
              />
            )}
          </Section>
          {position.data && position.data.shares > 0 ? (
            <p className="text-sm">
              {`Your shares: ${position.data.shares} · avg ${paise(position.data.avg_paise)} · P&L ${signedPaise(position.data.pnl_paise)} (${pct2f(position.data.pnl_pct)}) · today ${signedPaise(position.data.today_pnl_paise)}`}
            </p>
          ) : null}
          <Stats stock={data} />
          <Days symbol={data.symbol} interval={interval} mine={position.data?.days ?? []} />
        </Page>
      )}
    </QueryState>
  );
}

function PriceBlock({ stock }: { stock: StockOut }) {
  const q = stock.quote;
  return (
    <div className="space-y-1">
      <p className="text-4xl tabular-nums">{price(q.price)}</p>
      <p className="text-lg">
        <PriceChange change={q.change} changePct={q.change_pct} />
      </p>
      <p className="text-sm text-mist">{asOfText(q)}</p>
    </div>
  );
}

function RangePicker({
  value,
  onChange,
}: {
  value: StockRange;
  onChange: (r: StockRange) => void;
}) {
  const name = useId();
  return (
    <div role="radiogroup" aria-label="Chart range" className="flex flex-wrap gap-2">
      {RANGES.map((r) => (
        <label key={r.value} className="cursor-pointer">
          <input
            type="radio"
            name={name}
            value={r.value}
            checked={value === r.value}
            onChange={() => onChange(r.value)}
            className="peer sr-only"
          />
          <span className="inline-flex min-h-11 min-w-14 items-center justify-center rounded-md border border-rule px-3 text-sm peer-checked:border-marigold peer-checked:text-marigold peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-marigold">
            {r.label}
          </span>
        </label>
      ))}
    </div>
  );
}

function Stats({ stock }: { stock: StockOut }) {
  const q = stock.quote;
  return (
    <Section title="Today and the past year">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label="Open" value={price(q.open)} />
        <Stat label="High" value={price(q.high)} />
        <Stat label="Low" value={price(q.low)} />
        <Stat label="Previous close" value={price(q.prev_close)} />
        <Stat label="52-week low" value={price(stock.week52_low)} />
        <Stat label="52-week high" value={price(stock.week52_high)} />
      </div>
    </Section>
  );
}

function Days({
  symbol,
  interval,
  mine,
}: {
  symbol: string;
  interval: number;
  mine: PositionDay[];
}) {
  const [limit, setLimit] = useState(FEW_DAYS);
  const days = useQuery({
    queryKey: ["days", symbol, limit],
    queryFn: () => api.getStockDays(symbol, limit),
    refetchInterval: interval,
    placeholderData: keepPreviousData,
  });
  return (
    <Section title="Day by day">
      <QueryState query={days}>
        {(rows) =>
          rows.length === 0 ? (
            <p className="text-sm text-mist">No daily prices yet.</p>
          ) : (
            <>
              <DayTable rows={rows} mine={mine} />
              {limit < MANY_DAYS && rows.length >= limit ? (
                <Button variant="quiet" onClick={() => setLimit(MANY_DAYS)}>
                  Show more days
                </Button>
              ) : null}
            </>
          )
        }
      </QueryState>
    </Section>
  );
}

function DayTable({ rows, mine }: { rows: DayRow[]; mine: PositionDay[] }) {
  const byDate = new Map(mine.map((d) => [d.date, d]));
  // The columns appear once you hold or have held the stock.
  const yours = mine.some((d) => d.shares > 0 || d.pnl_paise !== 0);
  return (
    <div className="overflow-x-auto rounded-md border border-rule">
      <table className="w-full text-right text-sm tabular-nums" aria-label="Day by day">
        <thead className="bg-slate text-xs text-mist">
          <tr>
            <th scope="col" className="px-3 py-2 text-left font-normal">
              Date
            </th>
            <th scope="col" className="px-3 py-2 font-normal">
              Close
            </th>
            <th scope="col" className="px-3 py-2 font-normal">
              Change
            </th>
            <th scope="col" className="px-3 py-2 font-normal">
              Change %
            </th>
            {yours ? (
              <>
                <th scope="col" className="px-3 py-2 font-normal">
                  Your shares
                </th>
                <th scope="col" className="px-3 py-2 font-normal">
                  Your P&amp;L
                </th>
              </>
            ) : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.date} className="border-t border-rule">
              <th scope="row" className="px-3 py-2 text-left font-normal">
                {day(r.date)}
                {r.so_far ? <span className="ml-2 text-xs text-mist">so far</span> : null}
              </th>
              <td className="px-3 py-2">{price(r.close)}</td>
              <td className={`px-3 py-2 ${tone(r.change)}`}>{signedInr(r.change)}</td>
              <td className={`px-3 py-2 ${tone(r.change)}`}>{pct(r.change_pct)}</td>
              {yours ? <MineCells mine={byDate.get(r.date)} /> : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function tone(n: number | null): string {
  return n == null || n === 0 ? "text-mist" : n > 0 ? "text-gain" : "text-loss";
}

function MineCells({ mine }: { mine: PositionDay | undefined }) {
  if (!mine) {
    return (
      <>
        <td className="px-3 py-2 text-mist">–</td>
        <td className="px-3 py-2 text-mist">–</td>
      </>
    );
  }
  return (
    <>
      <td className="px-3 py-2">{mine.shares}</td>
      <td className={`px-3 py-2 ${tone(mine.pnl_paise)}`}>{signedPaise(mine.pnl_paise)}</td>
    </>
  );
}
