import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiError } from "@algo-trader/api-client";

import { Button } from "./ui";

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  return "Can't reach the API. Is it running?";
}

/** Loading → error with Retry → data. */
export function QueryState<T>({
  query,
  children,
}: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}) {
  if (query.isPending) {
    return (
      <p role="status" className="animate-pulse text-sm text-mist">
        Loading…
      </p>
    );
  }
  if (query.isError) {
    return (
      <div role="alert" className="space-y-3 rounded-md bg-slate px-4 py-4">
        <p>{errorMessage(query.error)}</p>
        <Button variant="quiet" onClick={() => void query.refetch()}>
          Retry
        </Button>
      </div>
    );
  }
  return <>{children(query.data)}</>;
}
