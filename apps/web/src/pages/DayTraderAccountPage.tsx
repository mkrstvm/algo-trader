import { api, type DayTraderLimits } from "@algo-trader/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";

import { QueryState, errorMessage } from "../components/QueryState";
import { Button, Notice, Page, Section, Stat, Tag } from "../components/ui";
import { inr } from "../format";

type Lot = { cost?: number };
type Position = { ticker?: string; product?: string; shares?: number; lots?: Lot[] };
type Portfolio = { cash?: number; positions?: Position[] };
type BrokerRecord = {
  at?: string;
  symbol?: string;
  side?: string;
  qty?: number;
  status?: string;
  paper_fill?: boolean;
  paper?: boolean;
};

function asPortfolio(data: unknown): Portfolio | null {
  return typeof data === "object" && data !== null ? (data as Portfolio) : null;
}

function brokerOrders(data: unknown): BrokerRecord[] {
  if (typeof data !== "object" || data === null) return [];
  const orders = (data as { orders?: unknown }).orders;
  return Array.isArray(orders) ? (orders as BrokerRecord[]) : [];
}

export default function DayTraderAccountPage() {
  const state = useQuery({ queryKey: ["daytrader", "state"], queryFn: api.getDayTraderState });
  return (
    <Page
      title="Paper account"
      subtitle={
        <>
          <Tag>Paper only</Tag>{" "}
          <Link to="/daytrader" className="underline underline-offset-2">
            Day trader
          </Link>
        </>
      }
    >
      <QueryState query={state}>
        {(s) => {
          const pf = asPortfolio(s.files.portfolio?.data);
          const orders = brokerOrders(s.files.broker?.data).slice().reverse();
          if (!pf) return <Notice>No paper trades yet.</Notice>;
          const positions = (pf.positions ?? []).filter((p) => (p.shares ?? 0) > 0);
          return (
            <>
              <div className="grid grid-cols-2 gap-3">
                <Stat label="Cash" value={inr(pf.cash)} />
                <Stat label="Open positions" value={String(positions.length)} />
              </div>
              <Section title="Positions">
                {positions.length === 0 ? (
                  <p className="text-sm text-mist">No open positions.</p>
                ) : (
                  <table aria-label="Positions" className="w-full text-sm">
                    <thead className="text-left text-mist">
                      <tr>
                        <th className="py-2 font-normal">Stock</th>
                        <th className="py-2 text-right font-normal">Shares</th>
                        <th className="py-2 font-normal">Product</th>
                        <th className="py-2 text-right font-normal">Cost</th>
                      </tr>
                    </thead>
                    <tbody>
                      {positions.map((p) => (
                        <tr key={p.ticker} className="border-t border-rule">
                          <td className="py-2">{p.ticker}</td>
                          <td className="py-2 text-right tabular-nums">{p.shares}</td>
                          <td className="py-2">{p.product}</td>
                          <td className="py-2 text-right tabular-nums">
                            {inr((p.lots ?? []).reduce((t, l) => t + (l.cost ?? 0), 0))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </Section>
              <Section title="Trade log" aside="Newest first">
                {orders.length === 0 ? (
                  <p className="text-sm text-mist">Nothing approved yet.</p>
                ) : (
                  <table aria-label="Trade log" className="w-full text-sm">
                    <thead className="text-left text-mist">
                      <tr>
                        <th className="py-2 font-normal">When</th>
                        <th className="py-2 font-normal">Order</th>
                        <th className="py-2 font-normal">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {orders.map((o, i) => (
                        <tr key={`${o.at}-${i}`} className="border-t border-rule align-top">
                          <td className="py-2 pr-2 text-mist">{o.at}</td>
                          <td className="py-2 pr-2">
                            {`${(o.side ?? "").toUpperCase()} ${o.qty ?? ""} ${o.symbol ?? ""}`}
                          </td>
                          <td className="py-2">
                            {o.status}
                            {o.paper_fill || o.paper ? " (paper)" : ""}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </Section>
            </>
          );
        }}
      </QueryState>
      <LimitsSection />
    </Page>
  );
}

const NUMBER_FIELDS: [keyof DayTraderLimits, string][] = [
  ["budget", "Paper money (₹)"],
  ["max_loss_per_trade_inr", "Max loss a trade (₹)"],
  ["max_daily_loss_inr", "Max loss a day (₹)"],
  ["max_trades_per_day", "Trades a day"],
];

function LimitsSection() {
  const config = useQuery({ queryKey: ["daytrader", "config"], queryFn: api.getDayTraderConfig });
  return (
    <Section title="Limits">
      <p className="text-sm text-mist">
        Budget and Risk use these. Paper trading is always on and can't be turned off here.
      </p>
      <QueryState query={config}>{(c) => <LimitsForm initial={c} />}</QueryState>
    </Section>
  );
}

function LimitsForm({ initial }: { initial: DayTraderLimits }) {
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(Object.entries(initial).map(([k, v]) => [k, String(v)])),
  );
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: () =>
      api.putDayTraderConfig({
        budget: Number(values.budget),
        max_loss_per_trade_inr: Number(values.max_loss_per_trade_inr),
        max_daily_loss_inr: Number(values.max_daily_loss_inr),
        max_trades_per_day: Number(values.max_trades_per_day),
        no_entries_before: values.no_entries_before ?? "",
        no_entries_after: values.no_entries_after ?? "",
        product: values.product === "CNC" ? "CNC" : "MIS",
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["daytrader"] }),
  });
  const set = (k: string, v: string) => setValues((old) => ({ ...old, [k]: v }));
  const input = "block min-h-11 w-full rounded-md border border-rule bg-ink px-3";

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <div className="grid grid-cols-2 gap-x-4 gap-y-3">
        {NUMBER_FIELDS.map(([k, title]) => (
          <label key={k} className="block space-y-1 text-sm">
            <span className="block text-mist">{title}</span>
            <input
              type="number"
              inputMode="numeric"
              value={values[k] ?? ""}
              onChange={(e) => set(k, e.target.value)}
              className={`${input} tabular-nums`}
            />
          </label>
        ))}
        {(
          [
            ["no_entries_before", "No entries before"],
            ["no_entries_after", "No entries after"],
          ] as const
        ).map(([k, title]) => (
          <label key={k} className="block space-y-1 text-sm">
            <span className="block text-mist">{title}</span>
            <input
              type="time"
              min="09:15"
              max="15:30"
              value={values[k] ?? ""}
              onChange={(e) => set(k, e.target.value)}
              className={input}
            />
          </label>
        ))}
        <label className="block space-y-1 text-sm">
          <span className="block text-mist">Product</span>
          <select
            value={values.product}
            onChange={(e) => set("product", e.target.value)}
            className={input}
          >
            <option value="MIS">MIS (intraday)</option>
            <option value="CNC">CNC (delivery)</option>
          </select>
        </label>
      </div>
      {save.isError ? (
        <div role="alert">
          <Notice tone="warn">{errorMessage(save.error)}</Notice>
        </div>
      ) : null}
      {save.isSuccess ? (
        <p role="status" className="text-sm text-gain">
          Saved.
        </p>
      ) : null}
      <Button type="submit" disabled={save.isPending}>
        {save.isPending ? "Saving…" : "Save limits"}
      </Button>
    </form>
  );
}
