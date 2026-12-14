import { api } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { QueryState } from "../components/QueryState";
import { Horizon, Page } from "../components/ui";

export default function StrategiesPage() {
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.getStrategies });
  return (
    <Page title="Strategies" subtitle="Each one screens the Nifty 50 every trading day.">
      <QueryState query={strategies}>
        {(list) => (
          <ul className="space-y-3">
            {list.map((s) => (
              <li key={s.id}>
                <Link
                  to="/strategies/$strategyId"
                  params={{ strategyId: s.id }}
                  className="block space-y-2 rounded-md bg-slate px-4 py-4 hover:bg-rule/60"
                >
                  <span className="block font-serif text-xl">{s.name}</span>
                  <span className="block text-sm text-mist">
                    <Horizon horizon={s.horizon} holdDays={s.hold_days} />
                  </span>
                  <span className="block text-sm">{s.summary}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </QueryState>
    </Page>
  );
}
