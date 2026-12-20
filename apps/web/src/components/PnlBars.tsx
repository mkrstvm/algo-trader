import { Bar, BarChart, Cell, ReferenceLine, ResponsiveContainer, XAxis, YAxis } from "recharts";

import { dayTicks } from "./TimeChart";

const GAIN = "#5cc8a1";
const LOSS = "#f08a8a";
const AXIS_TEXT = "#9aa8b4";
const GRID = "#2a3a48";

/** One bar per trading day, oldest on the left: gains up, losses down. */
export default function PnlBars({
  rows,
  summary,
}: {
  rows: { date: string; pnl_paise: number }[];
  summary: string;
}) {
  const tick = dayTicks(rows[0]?.date ?? "", rows.at(-1)?.date ?? "");
  return (
    <div role="img" aria-label={summary} className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <XAxis
            dataKey="date"
            tickFormatter={tick}
            tick={{ fill: AXIS_TEXT, fontSize: 12 }}
            axisLine={{ stroke: GRID }}
            tickLine={false}
            minTickGap={40}
          />
          <YAxis hide />
          <ReferenceLine y={0} stroke={GRID} />
          <Bar dataKey="pnl_paise" isAnimationActive={false}>
            {rows.map((r) => (
              <Cell key={r.date} fill={r.pnl_paise < 0 ? LOSS : GAIN} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
