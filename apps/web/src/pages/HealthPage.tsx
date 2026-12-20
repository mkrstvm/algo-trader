import { api, getHealth } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";

import { time } from "../format";

export default function HealthPage() {
  // Look up fetch at call time, so tests (and polyfills) can replace it.
  const { data, isPending, isError } = useQuery({
    queryKey: ["health"],
    queryFn: () => getHealth((...args) => fetch(...args)),
  });

  let message = "Checking…";
  let ok = false;
  if (isError) message = "API unreachable";
  else if (!isPending && data.database === "ok") {
    message = "API OK · Database OK";
    ok = true;
  } else if (!isPending) message = "Database unreachable";

  return (
    <section aria-labelledby="health-title" className="mx-auto max-w-3xl space-y-3">
      <h1 id="health-title" className="text-xl font-semibold">
        System health
      </h1>
      <p role="status" className={ok ? "text-emerald-400" : "text-amber-300"}>
        {message}
      </p>
      <Prices />
    </section>
  );
}

/** The delayed-prices job: when it last fetched, its last error and its next try. */
function Prices() {
  const status = useQuery({
    queryKey: ["market-status"],
    queryFn: api.getMarketStatus,
    refetchInterval: 15_000,
  });
  const prices = status.data?.prices;
  if (!prices) return null;
  const n = prices.symbols;
  return (
    <section aria-labelledby="prices-title" className="space-y-1 pt-4 text-sm">
      <h2 id="prices-title" className="font-serif text-lg">
        Prices
      </h2>
      <p>
        {prices.last_success_at
          ? `Last fetched ${time(prices.last_success_at)} (${n} ${n === 1 ? "stock" : "stocks"})`
          : "Not fetched yet."}
      </p>
      {prices.last_error ? (
        <p className="text-amber-300">{`Last error: ${prices.last_error}`}</p>
      ) : null}
      {prices.retry_at ? (
        <p className="text-mist">{`Next try at ${time(prices.retry_at)}`}</p>
      ) : null}
    </section>
  );
}
