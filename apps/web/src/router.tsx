import {
  createRootRoute,
  createRoute,
  createRouter,
  type RouterHistory,
} from "@tanstack/react-router";

import { Layout } from "./layout";
import DayTraderAccountPage from "./pages/DayTraderAccountPage";
import DayTraderPage from "./pages/DayTraderPage";
import DayTraderRunPage from "./pages/DayTraderRunPage";
import DayTraderSkillPage from "./pages/DayTraderSkillPage";
import HealthPage from "./pages/HealthPage";
import HomePage from "./pages/HomePage";
import DayPnlPage from "./pages/DayPnlPage";
import OrdersPage from "./pages/OrdersPage";
import PickPage from "./pages/PickPage";
import PluginsPage from "./pages/PluginsPage";
import PortfolioPage from "./pages/PortfolioPage";
import SavingsPage from "./pages/SavingsPage";
import StockPage from "./pages/StockPage";
import StrategiesPage from "./pages/StrategiesPage";
import StrategyPage from "./pages/StrategyPage";
import TodayPage from "./pages/TodayPage";
import TradingSettingsPage from "./pages/TradingSettingsPage";

const rootRoute = createRootRoute({ component: Layout });

// One createRoute call per path: a shared helper taking `path: string` would erase the literal
// paths that make <Link to> and useParams type-checked.
const routeTree = rootRoute.addChildren([
  createRoute({ getParentRoute: () => rootRoute, path: "/", component: HomePage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/picks", component: TodayPage }),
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
  createRoute({ getParentRoute: () => rootRoute, path: "/daytrader", component: DayTraderPage }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/daytrader/account",
    component: DayTraderAccountPage,
  }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/daytrader/runs/$runId",
    component: DayTraderRunPage,
  }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/daytrader/$skillId",
    component: DayTraderSkillPage,
  }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/stocks/$symbol",
    component: StockPage,
    // ?trade=buy|sell opens the order ticket.
    validateSearch: (s: Record<string, unknown>): { trade?: "buy" | "sell" } =>
      s.trade === "buy" || s.trade === "sell" ? { trade: s.trade } : {},
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/orders", component: OrdersPage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/portfolio", component: PortfolioPage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/portfolio/days", component: DayPnlPage }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/trading-settings",
    component: TradingSettingsPage,
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/savings", component: SavingsPage }),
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
