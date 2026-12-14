import {
  createRootRoute,
  createRoute,
  createRouter,
  type RouterHistory,
} from "@tanstack/react-router";

import { Layout } from "./layout";
import BacktestsPage from "./pages/BacktestsPage";
import BacktestPage from "./pages/BacktestPage";
import HealthPage from "./pages/HealthPage";
import PickPage from "./pages/PickPage";
import PluginsPage from "./pages/PluginsPage";
import StrategiesPage from "./pages/StrategiesPage";
import StrategyPage from "./pages/StrategyPage";
import TodayPage from "./pages/TodayPage";

const rootRoute = createRootRoute({ component: Layout });

// One createRoute call per path: a shared helper taking `path: string` would erase the literal
// paths that make <Link to> and useParams type-checked.
const routeTree = rootRoute.addChildren([
  createRoute({ getParentRoute: () => rootRoute, path: "/", component: TodayPage }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/runs/$runId/$symbol",
    component: PickPage,
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/strategies", component: StrategiesPage }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/strategies/$strategyId",
    component: StrategyPage,
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/backtests", component: BacktestsPage }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/backtests/$backtestId",
    component: BacktestPage,
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/plugins", component: PluginsPage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/health", component: HealthPage }),
]);

export function createAppRouter(history?: RouterHistory) {
  return createRouter({ routeTree, history, scrollRestoration: true });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
