import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { day } from "../format";
import type { Series } from "./chartColours";

const GRID = "#2a3a48"; // rule
const AXIS_TEXT = "#9aa8b4"; // mist

type Row<K extends string> = { date: string } & Partial<Record<K, number | null>>;

const monthTick = new Intl.DateTimeFormat("en-GB", {
  month: "short",
  year: "2-digit",
  timeZone: "Asia/Kolkata",
});

function tickDate(iso: string): string {
  return monthTick.format(new Date(`${iso}T00:00:00+05:30`));
}

/**
 * A line chart over trading days: a legend with line keys, a crosshair tooltip listing every
 * series, a visible text summary (also the chart's accessible name), and the numbers as a
 * table behind a disclosure.
 */
export default function TimeChart<K extends string>({
  rows,
  series,
  format,
  summary,
  tableLabel,
}: {
  rows: Row<K>[];
  series: Series<K>[];
  format: (n: number) => string;
  summary: string;
  tableLabel: string;
}) {
  return (
    <figure className="space-y-3">
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-mist">
        {series.map((s) => (
          <li key={s.key} className="flex items-center gap-2">
            <span
              className="block h-0.5 w-4 rounded-full"
              style={{ backgroundColor: s.colour }}
              aria-hidden="true"
            />
            {s.label}
          </li>
        ))}
      </ul>
      <div role="img" aria-label={summary} className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} strokeWidth={1} />
            <XAxis
              dataKey="date"
              tickFormatter={tickDate}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
              axisLine={{ stroke: GRID }}
              tickLine={false}
              minTickGap={48}
            />
            <YAxis
              domain={["auto", "auto"]}
              tickFormatter={format}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              width={72}
            />
            <Tooltip
              cursor={{ stroke: AXIS_TEXT, strokeWidth: 1 }}
              content={(props) => <ChartTooltip {...props} series={series} format={format} />}
            />
            {series.map((s) => (
              <Line
                key={s.key}
                dataKey={s.key}
                name={s.label}
                stroke={s.colour}
                strokeWidth={2}
                strokeLinecap="round"
                strokeLinejoin="round"
                dot={false}
                activeDot={{ r: 4, stroke: "#0f1a24", strokeWidth: 2 }}
                connectNulls={false}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="text-sm text-paper">{summary}</figcaption>
      <details className="text-sm">
        <summary className="flex min-h-11 cursor-pointer items-center text-mist">
          Show the numbers
        </summary>
        <div className="max-h-72 overflow-auto rounded-md border border-rule">
          <table className="w-full text-right tabular-nums" aria-label={tableLabel}>
            <thead className="sticky top-0 bg-slate text-xs text-mist">
              <tr>
                <th scope="col" className="px-3 py-2 text-left font-normal">
                  Date
                </th>
                {series.map((s) => (
                  <th key={s.key} scope="col" className="px-3 py-2 font-normal">
                    {s.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[...rows].reverse().map((row) => (
                <tr key={row.date} className="border-t border-rule">
                  <th scope="row" className="px-3 py-1.5 text-left font-normal text-mist">
                    {day(row.date)}
                  </th>
                  {series.map((s) => (
                    <td key={s.key} className="px-3 py-1.5">
                      {cell(row[s.key], format)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

function cell(value: number | null | undefined, format: (n: number) => string): string {
  return value == null ? "–" : format(value);
}

function ChartTooltip<K extends string>({
  active,
  payload,
  series,
  format,
}: {
  active?: boolean;
  payload?: ReadonlyArray<{ payload?: unknown }>;
  series: Series<K>[];
  format: (n: number) => string;
}) {
  const row = payload?.[0]?.payload as Row<K> | undefined;
  if (!active || !row) return null;
  return (
    <div className="space-y-1 rounded-md border border-rule bg-ink px-3 py-2 text-xs shadow-lg">
      <p className="text-mist">{day(row.date)}</p>
      {series.map((s) => (
        <p key={s.key} className="flex items-center gap-2">
          <span
            className="block h-0.5 w-3 rounded-full"
            style={{ backgroundColor: s.colour }}
            aria-hidden="true"
          />
          <span className="font-semibold text-paper tabular-nums">{cell(row[s.key], format)}</span>
          <span className="text-mist">{s.label}</span>
        </p>
      ))}
    </div>
  );
}
