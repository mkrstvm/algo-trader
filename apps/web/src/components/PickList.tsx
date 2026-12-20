import type { ScreenRunOut } from "@algo-trader/api-client";
import { Link } from "@tanstack/react-router";

import { inr } from "../format";
import { nseSymbol } from "../symbols";
import { AddToWatchlist } from "./AddToWatchlist";
import { ScoreBar } from "./ui";

/**
 * A run's ranked picks as cards (rank, name, price, score, the first two reasons), each with an
 * "Add to watchlist" beside it (outside the card's link), then the run's note.
 */
export function PickList({ run }: { run: ScreenRunOut }) {
  return (
    <>
      {run.picks.length ? (
        <ol className="space-y-2">
          {run.picks.map((pick) => (
            <li key={pick.symbol} className="space-y-2">
              <Link
                to="/runs/$runId/$symbol"
                params={{ runId: String(run.run_id), symbol: pick.symbol }}
                className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 rounded-md bg-slate px-4 py-3 hover:bg-rule/60"
              >
                <span className="font-serif text-3xl leading-none text-marigold">{pick.rank}</span>
                <span className="min-w-0 space-y-1">
                  <span className="flex items-baseline justify-between gap-3">
                    <span className="truncate font-semibold">{pick.name}</span>
                    <span className="shrink-0 tabular-nums">{inr(pick.price)}</span>
                  </span>
                  <span className="flex items-center justify-between gap-3">
                    <span className="truncate text-xs text-mist">{pick.symbol}</span>
                    <ScoreBar score={pick.score} />
                  </span>
                  {pick.reasons.slice(0, 2).map((reason) => (
                    <span key={reason} className="block text-sm text-paper/90">
                      {reason}
                    </span>
                  ))}
                </span>
              </Link>
              <div className="flex justify-end">
                <AddToWatchlist symbol={nseSymbol(pick.symbol)} />
              </div>
            </li>
          ))}
        </ol>
      ) : null}
      {run.note ? <p className="text-sm text-mist">{run.note}</p> : null}
    </>
  );
}
