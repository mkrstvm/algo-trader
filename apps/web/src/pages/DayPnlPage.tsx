import { api, type DayPnlOut } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Suspense, lazy, useState } from "react";

import { QueryState } from "../components/QueryState";
import { Button, Page, Section } from "../components/ui";
import { day, paise, signedPaise } from "../format";

// Recharts is most of the bundle: load it only on pages that draw a chart.
const PnlBars = lazy(() => import("../components/PnlBars"));

const FEW = 30;
const MANY = 250;

/** The chart's text summary: the total, and the best and worst days. */
export function pnlSummary(days: DayPnlOut[]): string {
  if (days.length === 0) return "No trading days yet.";
  const total = days.reduce((sum, d) => sum + d.pnl_paise, 0);
  const best = days.reduce((a, b) => (b.pnl_paise > a.pnl_paise ? b : a));
  const worst = days.reduce((a, b) => (b.pnl_paise < a.pnl_paise ? b : a));
  return (
    `Over ${days.length} trading days your P&L was ${signedPaise(total)}. ` +
    `Best day ${day(best.date)}: ${signedPaise(best.pnl_paise)}. ` +
    `Worst day ${day(worst.date)}: ${signedPaise(worst.pnl_paise)}.`
  );
}

export default function DayPnlPage() {
  const [limit, setLimit] = useState(FEW);
  const days = useQuery({
    queryKey: ["portfolio-days", limit],
    queryFn: () => api.getPortfolioDays(limit),
  });
  return (
    <Page
      title="Day-by-day P&L"
      subtitle="What your shares and trades made or lost each trading day, before charges."
    >
      <QueryState query={days}>
        {(rows) => (
          <>
            <Section title="Each day">
              <figure className="space-y-3">
                <Suspense
                  fallback={
                    <p role="status" className="h-56 text-sm text-mist">
                      Loading chart…
                    </p>
                  }
                >
                  <PnlBars rows={[...rows].reverse()} summary={pnlSummary(rows)} />
                </Suspense>
                <figcaption className="text-sm">{pnlSummary(rows)}</figcaption>
              </figure>
            </Section>
            <Section title="The numbers">
              <div className="overflow-x-auto rounded-md border border-rule">
                <table className="w-full text-right text-sm tabular-nums" aria-label="Day by day">
                  <thead className="bg-slate text-xs text-mist">
                    <tr>
                      <th scope="col" className="px-3 py-2 text-left font-normal">
                        Date
                      </th>
                      <th scope="col" className="px-3 py-2 font-normal">
                        P&amp;L that day
                      </th>
                      <th scope="col" className="px-3 py-2 font-normal">
                        Value at close
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.date} className="border-t border-rule">
                        <th scope="row" className="px-3 py-2 text-left font-normal">
                          {day(r.date)}
                        </th>
                        <td className={`px-3 py-2 ${tone(r.pnl_paise)}`}>
                          {signedPaise(r.pnl_paise)}
                        </td>
                        <td className="px-3 py-2">{paise(r.value_paise)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {limit < MANY && rows.length >= limit ? (
                <Button variant="quiet" onClick={() => setLimit(MANY)}>
                  Show more days
                </Button>
              ) : null}
              <p className="text-xs text-mist">
                Value at close is your Savings plus your shares at the day&rsquo;s closing prices.
              </p>
            </Section>
          </>
        )}
      </QueryState>
    </Page>
  );
}

function tone(n: number): string {
  return n === 0 ? "text-mist" : n > 0 ? "text-gain" : "text-loss";
}
