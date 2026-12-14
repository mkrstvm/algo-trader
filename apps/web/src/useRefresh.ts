import { ApiError, api } from "@algo-trader/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "./components/QueryState";

export const POLL_MS = 2000;

type State =
  | { phase: "idle" }
  | { phase: "running" }
  | { phase: "done" }
  | { phase: "failed"; message: string };

/**
 * Start a market refresh, poll its status every 2 s until it stops, then reload today's
 * lists. A refresh that is already running (409) is followed the same way.
 */
export function useRefresh() {
  const queryClient = useQueryClient();
  const [state, setState] = useState<State>({ phase: "idle" });
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      clearTimeout(timer.current);
    };
  }, []);

  const finish = useCallback(
    (next: State) => {
      if (!alive.current) return;
      setState(next);
      void queryClient.invalidateQueries({ queryKey: ["today"] });
    },
    [queryClient],
  );

  const poll = useCallback(async () => {
    try {
      for (;;) {
        const status = await api.getMarketStatus();
        if (!alive.current) return;
        if (!status.running) {
          const error = status.last?.error;
          finish(
            error
              ? { phase: "failed", message: `The refresh failed: ${error}` }
              : { phase: "done" },
          );
          return;
        }
        await new Promise((resolve) => {
          timer.current = setTimeout(resolve, POLL_MS);
        });
        if (!alive.current) return;
      }
    } catch (e) {
      finish({ phase: "failed", message: errorMessage(e) });
    }
  }, [finish]);

  const start = useCallback(async () => {
    setState({ phase: "running" });
    try {
      await api.refreshMarket();
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 409)) {
        finish({ phase: "failed", message: errorMessage(e) });
        return;
      }
    }
    await poll();
  }, [finish, poll]);

  return { state, start };
}
