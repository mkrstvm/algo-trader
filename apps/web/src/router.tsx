import {
  Link,
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
  type RouterHistory,
} from "@tanstack/react-router";

import HealthPage from "./pages/HealthPage";

// Spec §8 tabs. Only Today is live in M0; the rest arrive in M4.
const TABS = [
  { label: "Today", to: "/" },
  { label: "Strategies" },
  { label: "Backtests" },
  { label: "Plugins" },
] as const;

function Layout() {
  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 order-last border-t border-zinc-800 bg-zinc-950 md:static md:order-first md:w-48 md:border-t-0 md:border-r"
      >
        <ul className="flex justify-around md:flex-col md:gap-1 md:p-3">
          {TABS.map((tab) => (
            <li key={tab.label}>
              {"to" in tab ? (
                <Link
                  to={tab.to}
                  className="block px-3 py-3 text-sm text-zinc-300 [&.active]:font-semibold [&.active]:text-white"
                >
                  {tab.label}
                </Link>
              ) : (
                <span aria-disabled="true" className="block px-3 py-3 text-sm text-zinc-600">
                  {tab.label}
                </span>
              )}
            </li>
          ))}
        </ul>
      </nav>
      <div className="flex flex-1 flex-col pb-16 md:pb-0">
        <main className="flex-1 p-4 md:p-8">
          <Outlet />
        </main>
        <footer className="border-t border-zinc-800 p-4 text-xs text-zinc-400">
          ⚠ Experiment, not investment advice ·{" "}
          <Link to="/health" className="underline">
            System health
          </Link>
        </footer>
      </div>
    </div>
  );
}

function Today() {
  return (
    <section className="space-y-2">
      <h1 className="text-xl font-semibold">Today</h1>
      <p className="text-zinc-400">Top picks arrive in M2.</p>
    </section>
  );
}

const rootRoute = createRootRoute({ component: Layout });

const routeTree = rootRoute.addChildren([
  createRoute({ getParentRoute: () => rootRoute, path: "/", component: Today }),
  createRoute({ getParentRoute: () => rootRoute, path: "/health", component: HealthPage }),
]);

export function createAppRouter(history?: RouterHistory) {
  return createRouter({ routeTree, history });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
