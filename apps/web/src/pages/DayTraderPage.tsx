import { api, type DayTraderSkill, type DayTraderState } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { QueryState } from "../components/QueryState";
import { Notice, Page, Section, Tag } from "../components/ui";
import { DATA_NOTE, INTRO, NRI_NOTE, isTodayIst } from "../daytrader";
import { time } from "../format";

const FILE_KEY: Record<string, string> = {
  "watchlist.json": "watchlist",
  "entry.json": "entry",
  "plan.json": "plan",
  "timemachine.json": "timemachine",
  "orders.json": "orders",
  "state/risk.json": "risk",
  "state/broker.json": "broker",
  "portfolio.json": "portfolio",
  "alerts.json": "alerts",
};

function freshToday(skill: DayTraderSkill, state: DayTraderState | undefined): boolean {
  return skill.writes.some((w) => {
    const f = state?.files[FILE_KEY[w] ?? ""];
    return f != null && isTodayIst(f.updated_at);
  });
}

export default function DayTraderPage() {
  const skills = useQuery({ queryKey: ["daytrader", "skills"], queryFn: api.getDayTraderSkills });
  const state = useQuery({ queryKey: ["daytrader", "state"], queryFn: api.getDayTraderState });
  return (
    <Page title="Day trader" subtitle={<Tag>Paper only</Tag>}>
      <p className="max-w-prose">{INTRO}</p>
      <Notice tone="warn">{NRI_NOTE}</Notice>
      <p className="text-sm text-mist">{DATA_NOTE}</p>
      <Link to="/daytrader/account" className="inline-flex min-h-11 items-center text-marigold">
        Paper account
      </Link>
      <QueryState query={skills}>
        {(list) => (
          <>
            <Section title="One trade, step by step">
              <ol aria-label="One trade, step by step" className="grid gap-1 sm:grid-cols-3">
                {list
                  .filter((s) => s.step != null)
                  .map((s) => (
                    <li key={s.id}>
                      <Link
                        to="/daytrader/$skillId"
                        params={{ skillId: s.id }}
                        className="flex min-h-11 items-center gap-2 rounded-md px-2 hover:bg-slate"
                      >
                        <span>{`${s.step}. ${s.name}`}</span>
                        {freshToday(s, state.data) ? (
                          <span className="text-xs text-gain">✓ today</span>
                        ) : null}
                      </Link>
                    </li>
                  ))}
              </ol>
            </Section>
            <Section title="Skills">
              <ul aria-label="Skills" className="grid gap-3 sm:grid-cols-2">
                {list.map((s) => (
                  <li key={s.id}>
                    <Link
                      to="/daytrader/$skillId"
                      params={{ skillId: s.id }}
                      className="block h-full space-y-1 rounded-md border border-rule px-4 py-3 hover:border-mist"
                    >
                      <span className="block font-semibold">{s.name}</span>
                      <span className="block text-sm">{s.purpose}</span>
                      <span className="block text-xs text-mist">
                        {s.last_run
                          ? `Last run ${time(s.last_run.started_at)} · ${s.last_run.action_label} · ${s.last_run.status}`
                          : "Not run yet"}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </Section>
          </>
        )}
      </QueryState>
    </Page>
  );
}
