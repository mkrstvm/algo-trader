import { getHealth } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";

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
    </section>
  );
}
