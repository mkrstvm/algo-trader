import type { ButtonHTMLAttributes, ReactNode } from "react";

import { changeWords, pct } from "../format";

export function Page({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-serif text-3xl leading-tight">{title}</h1>
          {subtitle ? <p className="mt-1 text-sm text-mist">{subtitle}</p> : null}
        </div>
        {actions ? <div className="flex gap-2">{actions}</div> : null}
      </header>
      {children}
    </div>
  );
}

export function Section({
  title,
  aside,
  children,
}: {
  title: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 border-b border-rule pb-2">
        <h2 className="font-serif text-xl">{title}</h2>
        {aside ? <p className="text-sm text-mist">{aside}</p> : null}
      </div>
      {children}
    </section>
  );
}

type Variant = "primary" | "quiet";

export function Button({
  variant = "primary",
  className = "",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  const look =
    variant === "primary"
      ? "bg-marigold text-ink font-semibold hover:brightness-110"
      : "border border-rule text-paper hover:border-mist";
  return (
    <button
      type="button"
      className={`min-h-11 rounded-md px-4 text-sm disabled:cursor-not-allowed disabled:opacity-60 ${look} ${className}`}
      {...rest}
    />
  );
}

export function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-block rounded-full border border-rule px-2 py-0.5 text-xs text-mist">
      {children}
    </span>
  );
}

export function Notice({
  tone = "info",
  children,
}: {
  tone?: "info" | "warn";
  children: ReactNode;
}) {
  const look = tone === "warn" ? "border-marigold/60" : "border-rule";
  return (
    <div className={`rounded-md border-l-4 bg-slate px-4 py-3 text-sm text-paper ${look}`}>
      {children}
    </div>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-md bg-slate px-4 py-3">
      <p className="text-xs text-mist">{label}</p>
      <p className="mt-1 text-xl">{value}</p>
      {hint ? <p className="mt-0.5 text-xs text-mist">{hint}</p> : null}
    </div>
  );
}

/** A signed change: never colour alone (sign in the text, words for screen readers). */
export function Change({ value }: { value: number | null | undefined }) {
  const tone = value == null || value === 0 ? "text-mist" : value > 0 ? "text-gain" : "text-loss";
  return (
    <span className={tone} aria-label={changeWords(value)}>
      {pct(value)}
    </span>
  );
}

/** Score 0–100 as a thin bar with the number. */
export function ScoreBar({ score }: { score: number }) {
  const width = Math.max(0, Math.min(100, score));
  return (
    <div className="flex items-center gap-2" aria-label={`Score ${Math.round(score)} out of 100`}>
      <div className="h-1 w-20 overflow-hidden rounded-full bg-rule" aria-hidden="true">
        <div className="h-full bg-marigold" style={{ width: `${width}%` }} />
      </div>
      <span className="text-xs text-mist" aria-hidden="true">
        {Math.round(score)}
      </span>
    </div>
  );
}
