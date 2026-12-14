import { api } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";

import { QueryState } from "../components/QueryState";
import { Page, Section, Tag } from "../components/ui";

type Row = { id: string; name: string };

/** Brokers on the roadmap (spec §9). Real orders need an explicit, separate switch. */
const COMING: { name: string; phase: string }[] = [
  { name: "Paper trading", phase: "Phase 1" },
  { name: "Zerodha Kite", phase: "Phase 2" },
];

function Rows({ rows }: { rows: Row[] }) {
  return (
    <ul className="divide-y divide-rule">
      {rows.map((r) => (
        <li key={r.id} className="flex min-h-11 items-center justify-between gap-3 py-2">
          <span>{r.name}</span>
          <span className="text-xs text-mist">{r.id}</span>
        </li>
      ))}
    </ul>
  );
}

export default function PluginsPage() {
  const plugins = useQuery({ queryKey: ["plugins"], queryFn: api.getPlugins });
  return (
    <Page
      title="Plugins"
      subtitle="Data sources, strategies and brokers plug in without changing the app."
    >
      <QueryState query={plugins}>
        {(p) => (
          <>
            <Section title="Data sources">
              <Rows rows={p.data_sources} />
            </Section>
            <Section title="Strategies">
              <Rows rows={p.strategies} />
            </Section>
            <Section title="Brokers">
              <ul className="divide-y divide-rule">
                {p.brokers.map((b) => (
                  <li key={b.id} className="flex min-h-11 items-center justify-between gap-3 py-2">
                    <span>{b.name}</span>
                    <span className="text-xs text-mist">{b.id}</span>
                  </li>
                ))}
                {COMING.map((b) => (
                  <li
                    key={b.name}
                    className="flex min-h-11 items-center justify-between gap-3 py-2"
                  >
                    <span className="text-mist">{b.name}</span>
                    <Tag>{`${b.phase}, not available yet`}</Tag>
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
