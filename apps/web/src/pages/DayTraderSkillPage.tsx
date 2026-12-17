import { api, type DayTraderAction, type DayTraderSkill } from "@algo-trader/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { useMemo, useState, type FormEvent } from "react";

import { QueryState, errorMessage } from "../components/QueryState";
import { RunReport } from "../components/RunReport";
import { Button, Notice, Page, Section, Tag } from "../components/ui";
import { nextStep } from "../daytrader";
import {
  formFields,
  initialValues,
  toInputs,
  type FormField,
  type FormValues,
} from "../daytraderForm";
import { dayTime } from "../format";

export default function DayTraderSkillPage() {
  const { skillId } = useParams({ from: "/daytrader/$skillId" });
  const skills = useQuery({ queryKey: ["daytrader", "skills"], queryFn: api.getDayTraderSkills });
  return (
    <QueryState query={skills}>
      {(list) => {
        const skill = list.find((s) => s.id === skillId);
        if (!skill) {
          return (
            <Page title="Day trader">
              <Notice>{`There is no skill called ${skillId}.`}</Notice>
              <Link to="/daytrader" className="inline-flex min-h-11 items-center text-marigold">
                All skills
              </Link>
            </Page>
          );
        }
        return <Skill key={skill.id} skill={skill} next={nextStep(list, skill)} />;
      }}
    </QueryState>
  );
}

function Skill({ skill, next }: { skill: DayTraderSkill; next?: DayTraderSkill }) {
  const [actionId, setActionId] = useState(skill.actions[0]?.id ?? "");
  const action = skill.actions.find((a) => a.id === actionId) ?? skill.actions[0];
  const [runId, setRunId] = useState<number | null>(null);
  const runs = useQuery({
    queryKey: ["daytrader", "runs", skill.id],
    queryFn: () => api.getDayTraderRuns(skill.id),
  });

  return (
    <Page
      title={skill.name}
      subtitle={
        <>
          <Tag>Paper only</Tag>{" "}
          <Link to="/daytrader" className="underline underline-offset-2">
            All skills
          </Link>
        </>
      }
    >
      <p className="max-w-prose">{skill.purpose}</p>
      <Section title="How to use it">
        <p className="max-w-prose text-sm">{skill.how_to}</p>
        {skill.reads.length || skill.writes.length ? (
          <p className="text-xs text-mist">
            {skill.reads.length ? `Reads ${skill.reads.join(", ")}` : ""}
            {skill.reads.length && skill.writes.length ? " · " : ""}
            {skill.writes.length ? `Hands on ${skill.writes.join(", ")}` : ""}
          </p>
        ) : null}
      </Section>

      <Section title="Menu">
        <div role="radiogroup" aria-label="What do you want to do?" className="grid gap-2">
          {skill.actions.map((a) => (
            <label
              key={a.id}
              className="flex min-h-11 cursor-pointer items-start gap-3 rounded-md border border-rule px-3 py-2 has-[:checked]:border-marigold"
            >
              <input
                type="radio"
                name="action"
                value={a.id}
                checked={a.id === action?.id}
                onChange={() => setActionId(a.id)}
                className="mt-1 size-4 accent-marigold"
              />
              <span>
                <span className="block text-sm font-semibold">{a.label}</span>
                <span className="block text-xs text-mist">{a.help}</span>
              </span>
            </label>
          ))}
        </div>
        {action ? (
          <ActionForm key={action.id} skill={skill} action={action} onStarted={setRunId} />
        ) : null}
      </Section>

      {runId != null ? (
        <Section title="Result">
          <LiveRun id={runId} skillId={skill.id} next={next} />
        </Section>
      ) : null}

      <Section title="Recent runs">
        <QueryState query={runs}>
          {(list) =>
            list.length === 0 ? (
              <p className="text-sm text-mist">No runs yet.</p>
            ) : (
              <ul aria-label="Recent runs" className="divide-y divide-rule text-sm">
                {list.map((r) => (
                  <li key={r.id}>
                    <Link
                      to="/daytrader/runs/$runId"
                      params={{ runId: String(r.id) }}
                      className="flex min-h-11 flex-wrap items-center justify-between gap-x-3"
                    >
                      <span>{r.action_label}</span>
                      <span className="text-mist">{`${dayTime(r.started_at)} · ${r.status}`}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )
          }
        </QueryState>
      </Section>
    </Page>
  );
}

function ActionForm({
  skill,
  action,
  onStarted,
}: {
  skill: DayTraderSkill;
  action: DayTraderAction;
  onStarted: (id: number) => void;
}) {
  const fields = useMemo(() => formFields(action.inputs_schema), [action.inputs_schema]);
  const [values, setValues] = useState<FormValues>(() => initialValues(fields, action.defaults));
  const queryClient = useQueryClient();
  const start = useMutation({
    mutationFn: () =>
      api.startDayTraderRun({
        skill: skill.id,
        action: action.id,
        inputs: toInputs(fields, values),
      }),
    onSuccess: (r) => {
      onStarted(r.id);
      void queryClient.invalidateQueries({ queryKey: ["daytrader"] });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    start.mutate();
  }

  const set = (name: string, v: string) => setValues((old) => ({ ...old, [name]: v }));

  return (
    <form onSubmit={submit} noValidate className="space-y-4 pt-2">
      {fields.length ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {fields.map((f) => (
            <Field
              key={f.name}
              field={f}
              optional={!f.required && action.defaults[f.name] == null}
              value={values[f.name] ?? ""}
              onChange={set}
            />
          ))}
        </div>
      ) : null}
      {start.isError ? (
        <div role="alert">
          <Notice tone="warn">{errorMessage(start.error)}</Notice>
        </div>
      ) : null}
      <Button type="submit" disabled={start.isPending}>
        {start.isPending ? "Starting…" : "Run"}
      </Button>
    </form>
  );
}

function Field({
  field: f,
  optional,
  value,
  onChange,
}: {
  field: FormField;
  optional: boolean;
  value: string;
  onChange: (name: string, v: string) => void;
}) {
  const label = optional ? `${f.title} (optional)` : f.title;
  const input = "block min-h-11 w-full rounded-md border border-rule bg-ink px-3";
  if (f.kind === "boolean") {
    return (
      <label className="flex min-h-11 items-center gap-3 text-sm sm:col-span-2">
        <input
          type="checkbox"
          checked={value === "true"}
          onChange={(e) => onChange(f.name, e.target.checked ? "true" : "false")}
          className="size-4 accent-marigold"
        />
        {f.title}
      </label>
    );
  }
  return (
    <label className="block space-y-1 text-sm">
      <span className="block text-mist">{label}</span>
      {f.kind === "choice" ? (
        <select
          name={f.name}
          value={value}
          onChange={(e) => onChange(f.name, e.target.value)}
          className={input}
        >
          {optional ? <option value="">Any</option> : null}
          {f.choices?.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      ) : (
        <input
          name={f.name}
          type={f.kind === "number" || f.kind === "integer" ? "number" : "text"}
          inputMode={f.kind === "number" ? "decimal" : f.kind === "integer" ? "numeric" : undefined}
          min={f.min}
          max={f.max}
          step={f.kind === "integer" ? 1 : f.kind === "number" ? "any" : undefined}
          autoCapitalize={f.kind === "symbol" || f.kind === "symbols" ? "characters" : undefined}
          autoComplete="off"
          value={value}
          onChange={(e) => onChange(f.name, e.target.value)}
          className={`${input} ${f.kind === "number" || f.kind === "integer" ? "tabular-nums" : ""}`}
        />
      )}
      {f.help ? <span className="block text-xs text-mist">{f.help}</span> : null}
    </label>
  );
}

function LiveRun({ id, skillId, next }: { id: number; skillId: string; next?: DayTraderSkill }) {
  const queryClient = useQueryClient();
  const run = useQuery({
    queryKey: ["daytrader", "run", id],
    queryFn: async () => {
      const r = await api.getDayTraderRun(id);
      if (r.status !== "running") {
        void queryClient.invalidateQueries({ queryKey: ["daytrader", "runs", skillId] });
        void queryClient.invalidateQueries({ queryKey: ["daytrader", "state"] });
      }
      return r;
    },
    refetchInterval: (q) => (q.state.data?.status === "running" ? 1000 : false),
  });
  return <QueryState query={run}>{(r) => <RunReport run={r} next={next} />}</QueryState>;
}
