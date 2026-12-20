// Formats from AssetNest's content guidelines: ₹1,25,000 · 12 Dec 2026 · 4:30 pm · +2.4%.

const DASH = "–";
const MINUS = "−";

const inr0 = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});
const inr2 = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const pct1 = new Intl.NumberFormat("en-IN", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});
const dayFmt = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Asia/Kolkata",
});
const timeFmt = new Intl.DateTimeFormat("en-IN", {
  hour: "numeric",
  minute: "2-digit",
  hour12: true,
  timeZone: "Asia/Kolkata",
});

type Num = number | null | undefined;

/** Rupees: whole rupees from ₹1,000, paise below. */
export function inr(n: Num): string {
  if (n == null || !Number.isFinite(n)) return DASH;
  return (Math.abs(n) >= 1000 ? inr0 : inr2).format(n);
}

/** A share price, always with paise: ₹1,284.50, ₹1,25,000.50. */
export function price(n: Num): string {
  if (n == null || !Number.isFinite(n)) return DASH;
  return inr2.format(n);
}

const level2 = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** An index level, without ₹: 24,612.30. */
export function level(n: Num): string {
  if (n == null || !Number.isFinite(n)) return DASH;
  return level2.format(n).replace("-", MINUS);
}

/** A signed rupee change with paise: +₹15.20, −₹109.00. */
export function signedInr(n: Num): string {
  if (n == null || !Number.isFinite(n)) return DASH;
  const sign = n > 0 ? "+" : n < 0 ? MINUS : "";
  return `${sign}${inr2.format(Math.abs(n))}`;
}

/** A fraction as a signed percentage: 0.0243 → +2.4%. */
export function pct(x: Num): string {
  if (x == null || !Number.isFinite(x)) return DASH;
  return pct1.format(x).replace("-", MINUS);
}

const share0 = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 0 });

/** A fraction as an unsigned share: 0.4412 → 44%. For rates, not changes. */
export function share(x: Num): string {
  if (x == null || !Number.isFinite(x)) return DASH;
  return share0.format(x);
}

/** A value already in percent: 17.64 → +17.6%. */
export function pctPoints(x: Num): string {
  return x == null ? DASH : pct(x / 100);
}

/** A plain number with fixed decimals: 47.2 */
export function num(x: Num, digits = 1): string {
  if (x == null || !Number.isFinite(x)) return DASH;
  return x.toFixed(digits).replace("-", MINUS);
}

function parse(iso: string): Date {
  // A bare date is a trading day: read it as midnight in India.
  return new Date(/^\d{4}-\d{2}-\d{2}$/.test(iso) ? `${iso}T00:00:00+05:30` : iso);
}

export function day(iso: string | null | undefined): string {
  return iso ? dayFmt.format(parse(iso)) : DASH;
}

export function time(iso: string | null | undefined): string {
  return iso ? timeFmt.format(parse(iso)) : DASH;
}

export function dayTime(iso: string | null | undefined): string {
  return iso ? `${day(iso)}, ${time(iso)}` : DASH;
}

/** Words for a signed change, for screen readers: "up 2.4%" / "down 12.1%". */
export function changeWords(x: Num): string {
  if (x == null || !Number.isFinite(x)) return "no change";
  if (x === 0) return "no change";
  return `${x > 0 ? "up" : "down"} ${pct(Math.abs(x)).replace("+", "")}`;
}

/** Paise as rupees with paise, always: 1284500 → ₹12,845.00. */
export function paise(p: Num): string {
  return p == null || !Number.isFinite(p) ? DASH : price(p / 100);
}

/** A signed amount in paise: +₹152.00, −₹109.00. */
export function signedPaise(p: Num): string {
  return p == null || !Number.isFinite(p) ? DASH : signedInr(p / 100);
}

/**
 * What someone typed as rupees ("1,280.5", "₹500") in paise, or null when it isn't an amount:
 * negatives, three decimals and non-numbers are refused.
 */
export function rupeesToPaise(text: string): number | null {
  const t = text.replaceAll(",", "").replace("₹", "").trim();
  const m = /^(\d+)(?:\.(\d{1,2}))?$/.exec(t);
  if (!m) return null;
  const whole = Number(m[1]);
  const frac = Number((m[2] ?? "").padEnd(2, "0"));
  const total = whole * 100 + frac;
  return Number.isSafeInteger(total) ? total : null;
}

/** A clock time as typed by the API: "15:20" → "3:20 pm". */
export function clockText(hhmm: string): string {
  const [h = 0, m = 0] = hhmm.split(":").map(Number);
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
}

const pct2 = new Intl.NumberFormat("en-IN", {
  style: "percent",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: "exceptZero",
});

/** A fraction as a signed percentage with two decimals: 0.0276 → +2.76%. */
export function pct2f(x: Num): string {
  if (x == null || !Number.isFinite(x)) return DASH;
  return pct2.format(x).replace("-", MINUS);
}
