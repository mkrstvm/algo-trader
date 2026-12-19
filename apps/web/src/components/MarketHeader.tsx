import { level } from "../format";
import { useSession } from "../market";
import { Change } from "./ui";

/** NIFTY 50, its level and change, then whether the market is open. Nothing if unavailable. */
export function MarketHeader() {
  const session = useSession();
  if (!session.data) return null;
  const { nifty, status, label } = session.data;
  return (
    <p className="flex flex-wrap items-baseline gap-x-2 text-sm">
      <span className="text-xs text-mist">NIFTY 50</span>
      <span className="tabular-nums">{level(nifty.price)}</span>
      <Change value={nifty.change_pct} />
      <span className={status === "open" ? "text-gain" : "text-mist"}>{label}</span>
    </p>
  );
}
