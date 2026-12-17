import type { DayTraderRun, DayTraderSkill } from "@algo-trader/api-client";
import { Link } from "@tanstack/react-router";

import { dayTime } from "../format";
import { Notice } from "./ui";

function statusWords(run: DayTraderRun): string {
  if (run.status === "running") return "Running…";
  if (run.status === "timeout") return run.error ?? "Stopped: it took too long.";
  if (run.status === "failed") {
    return run.exit_code == null ? (run.error ?? "Failed") : `Failed (exit code ${run.exit_code})`;
  }
  return "Done";
}

/** A run's result: the skill's own report, its messages, the files it updated, the next step. */
export function RunReport({ run, next }: { run: DayTraderRun; next?: DayTraderSkill }) {
  const failed = run.status === "failed" || run.status === "timeout";
  return (
    <div className="space-y-3" aria-live="polite">
      <p className="text-sm">
        <span className={failed ? "font-semibold text-loss" : "font-semibold"}>
          {statusWords(run)}
        </span>
        {run.finished_at ? <span className="text-mist"> · {dayTime(run.finished_at)}</span> : null}
      </p>
      {run.stdout ? (
        <pre className="max-h-[32rem] overflow-y-auto rounded-md bg-slate p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap">
          {run.stdout}
        </pre>
      ) : run.status !== "running" ? (
        <Notice>The skill printed nothing.</Notice>
      ) : null}
      {run.stderr ? (
        <details open={failed} className="rounded-md border border-rule px-4 py-2 text-sm">
          <summary className="min-h-11 cursor-pointer content-center">Messages</summary>
          <pre className="mt-2 font-mono text-xs break-words whitespace-pre-wrap text-mist">
            {run.stderr}
          </pre>
        </details>
      ) : null}
      {run.files_changed.length ? (
        <p className="text-sm text-mist">Files updated: {run.files_changed.join(", ")}</p>
      ) : null}
      {next && run.status === "done" ? (
        <Link
          to="/daytrader/$skillId"
          params={{ skillId: next.id }}
          className="inline-flex min-h-11 items-center text-marigold"
        >
          {`Next: ${next.name}`}
        </Link>
      ) : null}
    </div>
  );
}
