import { api, type OrderOut } from "@algo-trader/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { QueryState, errorMessage } from "../components/QueryState";
import { Button, Page, Section } from "../components/ui";
import { dayTime, paise } from "../format";
import { usePriceInterval } from "../market";

const WAITING = ["OPEN", "TRIGGER PENDING"];
const STATUS_WORDS: Record<string, string> = {
  OPEN: "Waiting",
  "TRIGGER PENDING": "Waiting for trigger",
  COMPLETE: "Done",
  CANCELLED: "Cancelled",
  REJECTED: "Rejected",
};
const KIND_WORDS: Record<string, string> = {
  MARKET: "Market",
  LIMIT: "Limit",
  "SL-M": "Stop-loss",
};
const PRODUCT_WORDS: Record<string, string> = { CNC: "Delivery", MIS: "Intraday" };

/** The price an order is about: its fill, limit or trigger. */
function priceText(o: OrderOut): string {
  if (o.status === "COMPLETE") return `at ${paise(o.average_price_paise)}`;
  if (o.order_type === "LIMIT") return `at ${paise(o.price_paise)}`;
  if (o.order_type === "SL-M") return `if the price falls to ${paise(o.trigger_price_paise)}`;
  return "at the next new price";
}

export const LIMITS = [
  "Prices are free and delayed, a minute or more behind, and can miss a minute.",
  "Splits, bonuses and dividends don't change your holdings.",
  "Fills are idealised: no slippage and no partial fills. Real fills can be worse.",
];

export default function OrdersPage() {
  const interval = usePriceInterval();
  const orders = useQuery({
    queryKey: ["orders"],
    queryFn: api.getOrders,
    refetchInterval: interval,
  });
  return (
    <Page title="Orders" subtitle="Practice orders and what happened to them.">
      <QueryState query={orders}>
        {(all) =>
          all.length === 0 ? (
            <p className="text-sm text-mist">No orders yet. Buy from a stock&rsquo;s page.</p>
          ) : (
            <>
              <Section title="Waiting">
                <OrderList
                  label="Waiting orders"
                  rows={all.filter((o) => WAITING.includes(o.status))}
                  empty="No orders are waiting."
                  cancellable
                />
              </Section>
              <Section title="Done and cancelled">
                <OrderList
                  label="Done and cancelled orders"
                  rows={all.filter((o) => !WAITING.includes(o.status))}
                  empty="Nothing here yet."
                />
              </Section>
            </>
          )
        }
      </QueryState>
      <details className="rounded-md border border-rule p-4 text-sm">
        <summary className="min-h-11 cursor-pointer content-center">
          How practice trading works
        </summary>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-mist">
          {LIMITS.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      </details>
    </Page>
  );
}

function OrderList({
  label,
  rows,
  empty,
  cancellable = false,
}: {
  label: string;
  rows: OrderOut[];
  empty: string;
  cancellable?: boolean;
}) {
  const client = useQueryClient();
  const cancel = useMutation({
    mutationFn: (id: number) => api.cancelOrder(id),
    onSettled: () => {
      for (const key of ["orders", "savings", "portfolio"]) {
        void client.invalidateQueries({ queryKey: [key] });
      }
    },
  });
  if (rows.length === 0) return <p className="text-sm text-mist">{empty}</p>;
  return (
    <>
      <ul aria-label={label} className="divide-y divide-rule">
        {rows.map((o) => (
          <li key={o.order_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0 space-y-0.5">
              <p>
                <span className={o.transaction_type === "BUY" ? "text-gain" : "text-loss"}>
                  {o.transaction_type === "BUY" ? "Buy" : "Sell"}
                </span>{" "}
                {o.quantity}{" "}
                <Link
                  to="/stocks/$symbol"
                  params={{ symbol: o.tradingsymbol }}
                  className="font-semibold underline-offset-2 hover:underline"
                >
                  {o.tradingsymbol}
                </Link>{" "}
                <span className="text-mist">{priceText(o)}</span>
              </p>
              <p className="text-xs text-mist">
                {`${KIND_WORDS[o.order_type] ?? o.order_type} · ${PRODUCT_WORDS[o.product] ?? o.product} · ${dayTime(o.filled_at ?? o.placed_at)}`}
                {o.tag ? ` · ${o.tag}` : ""}
              </p>
              <p className="text-sm">
                <strong className="font-semibold">{STATUS_WORDS[o.status] ?? o.status}</strong>
                {o.status_message ? (
                  <span className="text-mist">{`: ${o.status_message}`}</span>
                ) : null}
                {o.blocked_paise > 0 ? (
                  <span className="text-mist">{` · ${paise(o.blocked_paise)} blocked`}</span>
                ) : null}
              </p>
            </div>
            {cancellable ? (
              <Button
                variant="quiet"
                disabled={cancel.isPending}
                onClick={() => cancel.mutate(o.order_id)}
              >
                Cancel <span className="sr-only">{o.tradingsymbol}</span>
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
      {cancel.isError ? (
        <p role="alert" className="text-sm text-loss">
          {errorMessage(cancel.error)}
        </p>
      ) : null}
    </>
  );
}
