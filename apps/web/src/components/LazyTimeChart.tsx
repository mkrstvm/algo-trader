import { Suspense, lazy, type ComponentProps } from "react";

import type TimeChartComponent from "./TimeChart";

// Recharts is most of the bundle: load it only on pages that draw a chart.
const TimeChart = lazy(() => import("./TimeChart"));

export function LazyTimeChart<K extends string>(
  props: ComponentProps<typeof TimeChartComponent<K>>,
) {
  return (
    <Suspense
      fallback={
        <p role="status" className="h-64 text-sm text-mist">
          Loading chart…
        </p>
      }
    >
      <TimeChart {...props} />
    </Suspense>
  );
}
