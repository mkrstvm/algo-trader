import { Link, Outlet } from "@tanstack/react-router";

const TABS = [
  { label: "Today", to: "/" },
  { label: "Strategies", to: "/strategies" },
  { label: "Backtests", to: "/backtests" },
  { label: "Day trader", to: "/daytrader" },
  { label: "Plugins", to: "/plugins" },
] as const;

export function Layout() {
  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-10 border-t border-rule bg-ink/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:static md:w-52 md:shrink-0 md:border-t-0 md:border-r md:bg-ink md:pb-0"
      >
        <p className="hidden px-5 pt-6 pb-4 font-serif text-lg md:block">Algo Trader</p>
        <ul className="grid grid-cols-5 md:grid-cols-1 md:gap-1 md:px-3">
          {TABS.map((tab) => (
            <li key={tab.to}>
              <Link
                to={tab.to}
                activeOptions={{ exact: tab.to === "/" }}
                className="flex min-h-14 items-center justify-center text-sm text-mist md:min-h-11 md:justify-start md:rounded-md md:px-3 [&.active]:font-semibold [&.active]:text-marigold md:[&.active]:bg-slate"
              >
                {tab.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <div className="flex min-w-0 flex-1 flex-col pb-[calc(3.5rem+env(safe-area-inset-bottom))] md:pb-0">
        <main className="flex-1 px-4 py-6 md:px-10 md:py-10">
          <Outlet />
        </main>
        <footer className="border-t border-rule px-4 py-4 text-xs text-mist md:px-10">
          <p className="mx-auto max-w-3xl">
            Experiment, not investment advice. Prices from Yahoo Finance, daily candles.{" "}
            <Link to="/health" className="underline underline-offset-2">
              System health
            </Link>
          </p>
        </footer>
      </div>
    </div>
  );
}
