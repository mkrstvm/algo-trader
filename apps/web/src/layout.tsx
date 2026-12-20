import { api } from "@algo-trader/api-client";
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useRouterState } from "@tanstack/react-router";

import { MarketHeader } from "./components/MarketHeader";
import { MoreMenu } from "./components/MoreMenu";
import { WatchlistPanel } from "./components/WatchlistPanel";
import { Notice } from "./components/ui";
import { paise } from "./format";
import { staleText, useSession } from "./market";
import { useIsWide } from "./useIsWide";

export const FOOTER = "Experiment, not investment advice. Prices from Yahoo Finance, delayed.";

/** Strategies is the current tab on today's picks, the strategy pages and their runs. */
function useOnStrategies(): boolean {
  const path = useRouterState({ select: (s) => s.location.pathname });
  return path === "/picks" || path.startsWith("/strategies") || path.startsWith("/runs/");
}

function StrategiesLink({ className }: { className: string }) {
  const current = useOnStrategies();
  return (
    <Link
      to="/picks"
      activeOptions={{ exact: true }}
      inactiveProps={current ? { "aria-current": "page" } : {}}
      className={className}
    >
      Strategies
    </Link>
  );
}

/** On a computer "/" is the Portfolio, so it is the current tab there too. */
function PortfolioLink({ className, wide }: { className: string; wide: boolean }) {
  const path = useRouterState({ select: (s) => s.location.pathname });
  const current = wide && path === "/";
  return (
    <Link
      to="/portfolio"
      inactiveProps={current ? { "aria-current": "page" } : {}}
      className={className}
    >
      Portfolio
    </Link>
  );
}

/** Savings available, always in view on a computer. */
function SavingsBalance() {
  const savings = useQuery({ queryKey: ["savings"], queryFn: api.getSavings });
  if (!savings.data) return null;
  return (
    <Link to="/savings" className="min-h-11 content-center text-sm text-mist hover:text-paper">
      Savings <span className="tabular-nums text-paper">{paise(savings.data.available_paise)}</span>
    </Link>
  );
}

function StaleBanner() {
  const session = useSession();
  const text = session.data ? staleText(session.data) : null;
  if (!text) return null;
  return (
    <div role="status" className="px-4 pt-3 lg:px-6">
      <Notice tone="warn">{text}</Notice>
    </div>
  );
}

const TAB =
  "flex min-h-14 items-center justify-center text-sm text-mist aria-[current=page]:font-semibold aria-[current=page]:text-marigold";
const TOP_LINK =
  "inline-flex min-h-11 items-center rounded-md px-3 text-sm text-mist hover:text-paper aria-[current=page]:text-marigold";

export function Layout() {
  const wide = useIsWide();
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-30 border-b border-rule bg-ink/95 backdrop-blur">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 lg:px-6">
          <Link to="/" className="min-h-11 content-center font-serif text-lg">
            Algo Trader
          </Link>
          <span className="rounded-full border border-marigold/60 px-2 py-0.5 text-xs text-marigold">
            Practice money
          </span>
          <MarketHeader />
          <div className="ml-auto flex items-center gap-3">
            {wide ? <SavingsBalance /> : null}
            {wide ? (
              <nav aria-label="Main" className="flex items-center gap-1">
                <PortfolioLink className={TOP_LINK} wide />
                <Link to="/orders" className={TOP_LINK}>
                  Orders
                </Link>
                <Link to="/savings" className={TOP_LINK}>
                  Savings
                </Link>
                <StrategiesLink className={TOP_LINK} />
                <MoreMenu />
              </nav>
            ) : (
              <MoreMenu />
            )}
          </div>
        </div>
      </header>
      <StaleBanner />
      <div className="flex flex-1">
        {wide ? (
          <aside
            aria-label="Watchlist"
            className="sticky top-16 h-[calc(100dvh-4rem)] w-96 shrink-0 overflow-y-auto border-r border-rule px-5 py-5"
          >
            <WatchlistPanel />
          </aside>
        ) : null}
        <div className="flex min-w-0 flex-1 flex-col">
          <main
            className={`flex-1 px-4 py-6 lg:px-10 lg:py-8 ${wide ? "" : "pb-[calc(5rem+env(safe-area-inset-bottom))]"}`}
          >
            <Outlet />
          </main>
          <footer
            className={`border-t border-rule px-4 py-4 text-xs text-mist lg:px-10 ${wide ? "" : "mb-[calc(3.5rem+env(safe-area-inset-bottom))]"}`}
          >
            <p className="mx-auto max-w-3xl">
              {FOOTER}{" "}
              <Link to="/health" className="underline underline-offset-2">
                System health
              </Link>
            </p>
          </footer>
        </div>
      </div>
      {wide ? null : (
        <nav
          aria-label="Main"
          className="fixed inset-x-0 bottom-0 z-30 border-t border-rule bg-ink/95 pb-[env(safe-area-inset-bottom)] backdrop-blur"
        >
          <ul className="grid grid-cols-5">
            <li>
              <Link to="/" activeOptions={{ exact: true }} className={TAB}>
                Watchlist
              </Link>
            </li>
            <li>
              <PortfolioLink className={TAB} wide={false} />
            </li>
            <li>
              <Link to="/orders" className={TAB}>
                Orders
              </Link>
            </li>
            <li>
              <Link to="/savings" className={TAB}>
                Savings
              </Link>
            </li>
            <li>
              <StrategiesLink className={TAB} />
            </li>
          </ul>
        </nav>
      )}
    </div>
  );
}
