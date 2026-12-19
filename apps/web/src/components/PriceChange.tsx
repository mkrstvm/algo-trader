import { price, signedInr, pct } from "../format";

/** "▲ +₹15.20 (+1.2%)", in words for screen readers: "up ₹15.20, up 1.2%". Never colour alone. */
export function PriceChange({
  change,
  changePct,
  className = "",
}: {
  change: number | null | undefined;
  changePct: number | null | undefined;
  className?: string;
}) {
  if (change == null || !Number.isFinite(change)) {
    return <span className={`text-mist ${className}`}>–</span>;
  }
  const up = change > 0;
  const down = change < 0;
  const tone = up ? "text-gain" : down ? "text-loss" : "text-mist";
  const arrow = up ? "▲ " : down ? "▼ " : "";
  const shownPct = changePct == null ? "" : ` (${pct(changePct)})`;
  const direction = up ? "up" : down ? "down" : "unchanged";
  const spokenPct =
    changePct == null || (!up && !down)
      ? ""
      : `, ${direction} ${pct(Math.abs(changePct)).replace("+", "")}`;
  return (
    <span className={`${tone} tabular-nums ${className}`}>
      <span aria-hidden="true">{`${arrow}${signedInr(change)}${shownPct}`}</span>
      <span className="sr-only">{`${direction} ${price(Math.abs(change))}${spokenPct}`}</span>
    </span>
  );
}
