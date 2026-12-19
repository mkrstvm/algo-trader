import { ApiError, api, type ScreenRunOut } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { PickList } from "../components/PickList";
import { QueryState } from "../components/QueryState";
import { Button, Horizon, Notice, Page, QualityNotice, Section } from "../components/ui";
import { day } from "../format";
import { useRefresh } from "../useRefresh";

export default function TodayPage() {
  const today = useQuery({ queryKey: ["today"], queryFn: api.getToday });
  const refresh = useRefresh();
  const running = refresh.state.phase === "running";
  const noData = today.error instanceof ApiError && today.error.status === 409;

  const button = (
    <Button onClick={() => void refresh.start()} disabled={running}>
      {running ? "Refreshing…" : "Refresh prices"}
    </Button>
  );

  return (
    <Page
      title="Today"
      subtitle={today.data ? `As of ${day(today.data.as_of)}` : undefined}
      actions={today.data ? button : undefined}
    >
      {refresh.state.phase === "failed" ? (
        <div role="alert">
          <Notice tone="warn">{refresh.state.message}</Notice>
        </div>
      ) : null}
      <p role="status" className="text-sm text-mist empty:hidden">
        {refresh.state.phase === "done" ? "Prices updated." : ""}
      </p>
      {noData ? (
        <div className="space-y-4 rounded-md bg-slate px-5 py-6">
          <h2 className="font-serif text-xl">No market data yet</h2>
          <p className="max-w-prose text-sm text-mist">
            Fetch daily prices for the Nifty 50 to see today&apos;s picks. The first refresh loads
            10 years of history and takes a few minutes.
          </p>
          {button}
        </div>
      ) : (
        <QueryState query={today}>
          {(data) => (
            <div className="space-y-10">
              {data.screens.map((run) => (
                <Screen key={run.run_id} run={run} />
              ))}
            </div>
          )}
        </QueryState>
      )}
      <Link
        to="/strategies"
        className="inline-flex min-h-11 items-center text-sm text-marigold underline-offset-2 hover:underline"
      >
        All strategies
      </Link>
    </Page>
  );
}

function Screen({ run }: { run: ScreenRunOut }) {
  return (
    <Section
      title={run.strategy.name}
      aside={<Horizon horizon={run.strategy.horizon} holdDays={run.strategy.hold_days} />}
    >
      <QualityNotice strategyId={run.strategy.id} />
      <PickList run={run} />
    </Section>
  );
}
