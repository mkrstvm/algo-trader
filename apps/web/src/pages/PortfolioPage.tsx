import { api, type PortfolioRow } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { QueryState } from "../components/QueryState";
import { Page, Section, Stat } from "../components/ui";
import { clockText, paise, pct2f, signedPaise } from "../format";
import { usePriceInterval } from "../market";

function tone(n: number | null | undefined): string {
  return n == null || n === 0 ? "text-mist" : n > 0 ? "text-gain" : "text-loss";
}

/** A signed amount with an arrow and words for screen readers: never colour alone. */
function Signed({ value, pct }: { value: number; pct?: number | null }) {
  const arrow = value > 0 ? "▲ " : value < 0 ? "▼ " : "";
  const spoken = value > 0 ? "gain of" : value < 0 ? "loss of" : "no change,";
  const shown = `${arrow}${signedPaise(value)}${pct == null ? "" : ` (${pct2f(pct)})`}`;
  return (
    <span className={tone(value)}>
      <span aria-hidden="true">{shown}</span>
      <span className="sr-only">{`${spoken} ${paise(Math.abs(value))}`}</span>
    </span>
  );
}

export default function PortfolioPage() {
  const interval = usePriceInterval();
  const folio = useQuery({
    queryKey: ["portfolio"],
    queryFn: api.getPortfolio,
    refetchInterval: interval,
  });
  const settings = useQuery({ queryKey: ["trading-settings"], queryFn: api.getTradingSettings });
  const sellAt = settings.data ? clockText(settings.data.squareoff_at) : "the square-off time";
  return (
    <Page
      title="Portfolio"
      subtitle="Practice shares and what they're worth now."
      actions={
        <Link
          to="/portfolio/days"
          className="inline-flex min-h-11 items-center rounded-md border border-rule px-4 text-sm hover:border-mist"
        >
          Day-by-day P&amp;L
        </Link>
      }
    >
      <QueryState query={folio}>
        {({ summary: s, holdings, intraday }) => {
          const none = holdings.length === 0 && intraday.length === 0;
          return (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <Stat label="Invested" value={paise(s.invested_paise)} />
                <Stat label="Current value" value={paise(s.current_paise)} />
                <Stat label="P&L" value={<Signed value={s.pnl_paise} pct={s.pnl_pct} />} />
                <Stat
                  label="Today's P&L"
                  value={<Signed value={s.today_pnl_paise} pct={s.today_pct} />}
                />
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Stat label="Realised from sales" value={<Signed value={s.realised_paise} />} />
                <Stat label="Charges paid" value={paise(s.charges_paise)} />
                <Stat
                  label="Overall"
                  value={<Signed value={s.overall_paise} />}
                  hint="After charges, all time"
                />
              </div>
              <p className="text-sm text-mist">
                Savings available{" "}
                <Link to="/savings" className="text-paper underline underline-offset-2">
                  {paise(s.available_paise)}
                </Link>
              </p>
              {none ? (
                <p className="text-sm text-mist">
                  You don&rsquo;t hold any shares yet. Find a stock in your watchlist or Strategies
                  and tap Buy.
                  {s.available_paise === 0 && s.current_paise === 0
                    ? " Add practice money in Savings first."
                    : ""}
                </p>
              ) : null}
              {holdings.length ? (
                <Section title="Holdings">
                  <Table label="Holdings" rows={holdings} />
                </Section>
              ) : null}
              {intraday.length ? (
                <Section title="Intraday" aside={`Sells at ${sellAt}`}>
                  <Table label="Intraday" rows={intraday} />
                </Section>
              ) : null}
            </>
          );
        }}
      </QueryState>
    </Page>
  );
}

const TH = "px-3 py-2 font-normal";

function Table({ label, rows }: { label: string; rows: PortfolioRow[] }) {
  return (
    // relative: the screen-reader-only spans in the cells are absolutely positioned, and must be
    // clipped by this scroller, or they widen the whole page.
    <div className="relative overflow-x-auto rounded-md border border-rule">
      <table className="w-full text-right text-sm tabular-nums" aria-label={label}>
        <thead className="bg-slate text-xs text-mist">
          <tr>
            <th scope="col" className={`${TH} text-left`}>
              Stock
            </th>
            {["Shares", "Avg cost", "Price", "Value", "P&L", "Today"].map((h) => (
              <th key={h} scope="col" className={TH}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={`${r.tradingsymbol}-${r.product}`} className="border-t border-rule">
              <th scope="row" className="px-3 py-2 text-left font-normal">
                <Link
                  to="/stocks/$symbol"
                  params={{ symbol: r.tradingsymbol }}
                  className="block font-semibold hover:underline"
                >
                  {r.tradingsymbol}
                  <span className="block text-xs font-normal text-mist">{r.name}</span>
                </Link>
              </th>
              <td className="px-3 py-2">{r.shares}</td>
              <td className="px-3 py-2">{paise(r.avg_paise)}</td>
              <td className="px-3 py-2">{paise(r.price_paise)}</td>
              <td className="px-3 py-2">{paise(r.value_paise)}</td>
              <td className="px-3 py-2">
                <Signed value={r.pnl_paise} pct={r.pnl_pct} />
              </td>
              <td className="px-3 py-2">
                <Signed value={r.today_pnl_paise} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
