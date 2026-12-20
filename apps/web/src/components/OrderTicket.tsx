import { api, type OrderIn, type OrderOut } from "@algo-trader/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { clockText, paise, rupeesToPaise } from "../format";
import { useDebounced } from "../useDebounced";
import { errorMessage } from "./QueryState";
import { Button } from "./ui";

type Side = "BUY" | "SELL";
type Product = "CNC" | "MIS";
type Kind = "MARKET" | "LIMIT" | "SL-M";

const KINDS: { value: Kind; label: string }[] = [
  { value: "MARKET", label: "Market" },
  { value: "LIMIT", label: "Limit" },
  { value: "SL-M", label: "Stop-loss" },
];

/** What happened to a placed order, in one sentence. */
export function placedText(o: OrderOut): string {
  const verb = o.transaction_type === "BUY" ? "buy" : "sell";
  const past = o.transaction_type === "BUY" ? "bought" : "sold";
  const what = `${o.quantity} ${o.tradingsymbol}`;
  if (o.status === "COMPLETE") return `Done: ${past} ${what} at ${paise(o.average_price_paise)}.`;
  if (o.status === "REJECTED") return `Rejected: ${o.status_message ?? "the order was refused."}`;
  if (o.order_type === "SL-M") {
    return `Waiting: ${verb} ${what} if the price falls to ${paise(o.trigger_price_paise)}.`;
  }
  if (o.order_type === "LIMIT") return `Waiting: ${verb} ${what} at ${paise(o.price_paise)}.`;
  return `Waiting: ${verb} ${what} at the next new price.`;
}

function Choice<T extends string>({
  legend,
  value,
  onChange,
  options,
}: {
  legend: string;
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string; help?: ReactNode }[];
}) {
  const name = useId();
  return (
    <fieldset className="space-y-2">
      <legend className="text-xs text-mist">{legend}</legend>
      <div role="radiogroup" aria-label={legend} className="flex flex-wrap gap-2">
        {options.map((o) => (
          <label key={o.value} className="cursor-pointer">
            <input
              type="radio"
              name={name}
              value={o.value}
              checked={value === o.value}
              onChange={() => onChange(o.value)}
              className="peer sr-only"
            />
            <span className="inline-flex min-h-11 min-w-20 items-center justify-center rounded-md border border-rule px-3 text-sm peer-checked:border-marigold peer-checked:text-marigold peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-marigold">
              {o.label}
            </span>
          </label>
        ))}
      </div>
      {options.find((o) => o.value === value)?.help ? (
        <p className="text-xs text-mist">{options.find((o) => o.value === value)?.help}</p>
      ) : null}
    </fieldset>
  );
}

const FIELD = "min-h-11 w-full rounded-md border border-rule bg-slate px-3 text-sm tabular-nums";

/** Buy or sell one stock: product, order type, shares, a live preview, and the placed result. */
export function OrderTicket({
  symbol,
  side,
  onClose,
}: {
  symbol: string;
  side: Side;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const [product, setProduct] = useState<Product>("CNC");
  const [kind, setKind] = useState<Kind>("MARKET");
  const [shares, setShares] = useState("1");
  const [limit, setLimit] = useState("");
  const [trigger, setTrigger] = useState("");
  const [placed, setPlaced] = useState<OrderOut | null>(null);

  const settings = useQuery({ queryKey: ["trading-settings"], queryFn: api.getTradingSettings });
  const sellAt = settings.data ? clockText(settings.data.squareoff_at) : "the square-off time";

  const quantity = /^\d+$/.test(shares.trim()) ? Number(shares.trim()) : null;
  const limitPaise = kind === "LIMIT" ? rupeesToPaise(limit) : null;
  const triggerPaise = kind === "SL-M" ? rupeesToPaise(trigger) : null;
  const body: OrderIn = {
    tradingsymbol: symbol,
    transaction_type: side,
    product,
    order_type: kind,
    quantity: quantity ?? 0,
    price_paise: limitPaise,
    trigger_price_paise: triggerPaise,
  };
  const ready =
    quantity !== null &&
    quantity > 0 &&
    (kind !== "LIMIT" || limitPaise !== null) &&
    (kind !== "SL-M" || triggerPaise !== null);
  const settled = useDebounced(JSON.stringify(body), 300);
  const preview = useQuery({
    queryKey: ["preview", settled],
    queryFn: () => api.previewOrder(JSON.parse(settled) as OrderIn),
    enabled: ready && settled === JSON.stringify(body),
    placeholderData: (old) => old,
  });

  const place = useMutation({
    mutationFn: () => api.placeOrder(body),
    onSuccess: (o) => {
      setPlaced(o);
      for (const key of ["savings", "orders", "portfolio", "position", "preview"]) {
        void client.invalidateQueries({ queryKey: [key] });
      }
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ready) place.mutate();
  };

  const p = ready ? preview.data : undefined;
  const typed =
    (kind === "LIMIT" && limit.trim() !== "" && limitPaise === null) ||
    (kind === "SL-M" && trigger.trim() !== "" && triggerPaise === null)
      ? "Enter a price like 1,280.50."
      : null;
  const error = typed ?? p?.errors[0] ?? (place.isError ? errorMessage(place.error) : null);
  const word = side === "BUY" ? "Buy" : "Sell";
  const count = quantity ?? 0;

  return (
    <form
      aria-label={`${word} ${symbol}`}
      onSubmit={submit}
      className="space-y-4 rounded-md border border-rule p-4"
    >
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-serif text-lg">{`${word} ${symbol}`}</h3>
        <Button variant="quiet" onClick={onClose}>
          Close
        </Button>
      </div>
      <Choice
        legend="Product"
        value={product}
        onChange={setProduct}
        options={[
          { value: "CNC", label: "Delivery", help: "Keep the shares as long as you like." },
          {
            value: "MIS",
            label: "Intraday",
            help: `The app sells them at ${sellAt} today.`,
          },
        ]}
      />
      <Choice
        legend="Order type"
        value={kind}
        onChange={setKind}
        options={KINDS.filter((k) => k.value !== "SL-M" || side === "SELL")}
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-xs text-mist">
          Shares
          <input
            type="number"
            min={1}
            max={100000}
            step={1}
            value={shares}
            onChange={(e) => setShares(e.target.value)}
            className={FIELD}
          />
        </label>
        {kind === "LIMIT" ? (
          <label className="flex flex-col gap-1 text-xs text-mist">
            Limit price
            <input
              inputMode="decimal"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
              className={FIELD}
            />
          </label>
        ) : null}
        {kind === "SL-M" ? (
          <label className="flex flex-col gap-1 text-xs text-mist">
            Trigger price
            <input
              inputMode="decimal"
              value={trigger}
              onChange={(e) => setTrigger(e.target.value)}
              className={FIELD}
            />
          </label>
        ) : null}
      </div>

      {p && !typed ? (
        <div className="space-y-1 text-sm">
          <p className="tabular-nums">
            {`${side === "BUY" ? "Cost" : "Proceeds"} ≈ ${paise(p.value_paise)} · Charges ≈ ${paise(p.charges_paise)}`}
          </p>
          <p className="text-mist">{`Available in Savings ${paise(p.available_paise)}`}</p>
          {p.note ? <p className="text-mist">{p.note}</p> : null}
        </div>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-loss">
          {error}
        </p>
      ) : null}
      {placed ? (
        <p role="status" className="text-sm">
          {placedText(placed)}{" "}
          <Link to="/orders" className="underline underline-offset-2">
            See Orders
          </Link>
        </p>
      ) : null}

      <Button
        type="submit"
        disabled={!ready || place.isPending || Boolean(error) || preview.isFetching}
      >
        {`${word} ${count} ${count === 1 ? "share" : "shares"}`}
      </Button>
    </form>
  );
}
