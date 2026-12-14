import { api, type StrategyOut } from "@algo-trader/api-client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { useMemo, useState, type FormEvent } from "react";

import { PickList } from "../components/PickList";
import { QueryState, errorMessage } from "../components/QueryState";
import { Button, Horizon, Notice, Page, QualityNotice, Section } from "../components/ui";
import { day } from "../format";
import { fieldsOf, fillRule, toParams, valuesOf, type Values } from "../params";

export default function StrategyPage() {
  const { strategyId } = useParams({ from: "/strategies/$strategyId" });
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.getStrategies });
  return (
    <QueryState query={strategies}>
      {(list) => {
        const strategy = list.find((s) => s.id === strategyId);
        if (!strategy) {
          return (
            <Page title="Strategies">
              <Notice>{`There is no strategy called ${strategyId}.`}</Notice>
              <Link to="/strategies" className="inline-flex min-h-11 items-center text-marigold">
                All strategies
              </Link>
            </Page>
          );
        }
        return <Strategy key={strategy.id} strategy={strategy} />;
      }}
    </QueryState>
  );
}

function Strategy({ strategy }: { strategy: StrategyOut }) {
  const defaults = useMemo(() => valuesOf(strategy.defaults), [strategy.defaults]);
  const fields = useMemo(() => fieldsOf(strategy.params_schema), [strategy.params_schema]);
  const [values, setValues] = useState<Values>(defaults);
  const run = useMutation({
    mutationFn: (params: Record<string, number>) =>
      api.runScreen({ strategy_id: strategy.id, params }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    run.mutate(toParams(values));
  }

  return (
    <Page
      title={strategy.name}
      subtitle={<Horizon horizon={strategy.horizon} holdDays={strategy.hold_days} />}
    >
      <p className="max-w-prose">{strategy.summary}</p>
      <QualityNotice strategyId={strategy.id} />

      <Section title="Rules">
        <table className="w-full text-sm" aria-label="Rules">
          <tbody>
            {strategy.rules.map((r) => (
              <tr key={r.step} className="border-b border-rule align-top last:border-0">
                <th scope="row" className="w-2/5 py-2 pr-4 text-left font-normal text-mist">
                  {r.step}
                </th>
                <td className="py-2">{fillRule(r.rule, values, defaults)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title="Parameters">
        <form onSubmit={submit} noValidate className="space-y-5">
          <div className="grid grid-cols-2 items-end gap-x-4 gap-y-3">
            {fields.map((f) => (
              <label key={f.name} className="block space-y-1 text-sm">
                <span className="block text-mist">{f.title}</span>
                <input
                  type="number"
                  inputMode="decimal"
                  name={f.name}
                  min={f.min}
                  max={f.max}
                  step={f.step}
                  value={values[f.name] ?? ""}
                  onChange={(e) => setValues((v) => ({ ...v, [f.name]: e.target.value }))}
                  className="block min-h-11 w-full rounded-md border border-rule bg-ink px-3 tabular-nums"
                />
              </label>
            ))}
          </div>
          {run.isError ? (
            <div role="alert">
              <Notice tone="warn">{errorMessage(run.error)}</Notice>
            </div>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={run.isPending}>
              {run.isPending ? "Running…" : "Run now"}
            </Button>
            <Button variant="quiet" onClick={() => setValues(defaults)}>
              Reset to defaults
            </Button>
          </div>
        </form>
      </Section>

      {run.isSuccess ? (
        <Section title="Result" aside={`As of ${day(run.data.as_of)}`}>
          <PickList run={run.data} />
        </Section>
      ) : null}
    </Page>
  );
}
