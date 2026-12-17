// Shared day-trader copy and helpers (copy fixed by the M5 plan's Global Constraints).

import type { DayTraderSkill } from "@algo-trader/api-client";

export const INTRO =
  "Eleven skills for day trading NSE stocks, run on paper. Nothing here can place a real order.";
export const NRI_NOTE =
  "If you are an NRI, Zerodha does not allow intraday (MIS) trades. Use these results to learn, not as a plan for a real NRI account.";
export const DATA_NOTE =
  "Free, unofficial data (Yahoo, NSE website): it can lag, change or fail. Check anything that matters in Kite.";

/** The skill after this one in the one-trade flow. */
export function nextStep(skills: DayTraderSkill[], skill: DayTraderSkill) {
  return skill.step == null ? undefined : skills.find((s) => s.step === (skill.step ?? 0) + 1);
}

const istDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" });

/** Same calendar day in India. */
export function isTodayIst(iso: string, now = new Date()): boolean {
  return istDay.format(new Date(iso)) === istDay.format(now);
}
