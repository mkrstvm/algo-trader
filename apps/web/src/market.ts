// Live market data: the session, delayed prices and how often to ask for them.
import { api, type QuoteOut, type SessionOut } from "@algo-trader/api-client";
import { useQuery, type UseQueryResult } from "@tanstack/react-query";

import { day, time } from "./format";

/** How often price queries refetch while the market is open, and otherwise. */
export const OPEN_INTERVAL = 5_000;
export const CLOSED_INTERVAL = 60_000;

export function useSession(): UseQueryResult<SessionOut> {
  return useQuery({ queryKey: ["session"], queryFn: api.getSession, refetchInterval: 15_000 });
}

/** 5 s while the market is open, else 60 s. */
export function usePriceInterval(): number {
  const session = useSession();
  return session.data?.status === "open" ? OPEN_INTERVAL : CLOSED_INTERVAL;
}

export function useQuotes(symbols: string[]): UseQueryResult<QuoteOut[]> {
  const interval = usePriceInterval();
  return useQuery({
    queryKey: ["quotes", ...symbols],
    queryFn: () => api.getQuotes(symbols),
    enabled: symbols.length > 0,
    refetchInterval: interval,
  });
}

const istDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" });

/** The India date (YYYY-MM-DD) of an instant. */
function indiaDate(at: Date): string {
  return istDay.format(at);
}

/** Where a price comes from: "Delayed · as of 11:42 am", with the date if it isn't today. */
export function asOfText(q: QuoteOut, now: Date = new Date()): string {
  if (q.kind === "minute" && q.as_of) {
    const earlier = indiaDate(new Date(q.as_of)) !== indiaDate(now);
    return `Delayed · as of ${time(q.as_of)}${earlier ? `, ${day(q.as_of)}` : ""}`;
  }
  if (q.kind === "close" && q.close_date) return `Closing price, ${day(q.close_date)}`;
  return "No price yet";
}

/** The banner text when prices have stopped updating, else null. */
export function staleText(s: SessionOut): string | null {
  if (!s.stale) return null;
  return s.last_update_at
    ? `Prices aren't updating. Last update ${time(s.last_update_at)}.`
    : "Prices aren't updating.";
}
