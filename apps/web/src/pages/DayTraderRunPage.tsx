import { api } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";

import { QueryState } from "../components/QueryState";
import { RunReport } from "../components/RunReport";
import { Page, Section, Tag } from "../components/ui";
import { dayTime } from "../format";

export default function DayTraderRunPage() {
  const { runId } = useParams({ from: "/daytrader/runs/$runId" });
  const run = useQuery({
    queryKey: ["daytrader", "run", Number(runId)],
    queryFn: () => api.getDayTraderRun(Number(runId)),
    refetchInterval: (q) => (q.state.data?.status === "running" ? 1000 : false),
  });
  return (
    <QueryState query={run}>
      {(r) => (
        <Page
          title={r.action_label}
          subtitle={
            <>
              <Tag>Paper only</Tag>{" "}
              <Link
                to="/daytrader/$skillId"
                params={{ skillId: r.skill }}
                className="underline underline-offset-2"
              >
                Back to the skill
              </Link>
              {` · ${dayTime(r.started_at)}`}
            </>
          }
        >
          {Object.keys(r.inputs).length ? (
            <Section title="Inputs">
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                {Object.entries(r.inputs).map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="text-mist">{k}</dt>
                    <dd className="break-words">{Array.isArray(v) ? v.join(", ") : String(v)}</dd>
                  </div>
                ))}
              </dl>
            </Section>
          ) : null}
          <Section title="Result">
            <RunReport run={r} />
          </Section>
        </Page>
      )}
    </QueryState>
  );
}
