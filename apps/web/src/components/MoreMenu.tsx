import { Link } from "@tanstack/react-router";
import { useEffect, useId, useRef, useState } from "react";

const LINKS = [
  { label: "Day trader", to: "/daytrader" },
  { label: "Trading settings", to: "/trading-settings" },
  { label: "Plugins", to: "/plugins" },
  { label: "System health", to: "/health" },
] as const;

/** "More": the pages you need less often. Closes on Escape, a click outside, or a choice. */
export function MoreMenu() {
  const [open, setOpen] = useState(false);
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    const onPointer = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onPointer);
    };
  }, [open]);

  return (
    <div ref={box} className="relative">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="min-h-11 rounded-md px-3 text-sm text-mist hover:text-paper aria-expanded:text-paper"
      >
        More
      </button>
      {open ? (
        <ul
          id={id}
          aria-label="More pages"
          className="absolute right-0 z-40 mt-1 w-48 rounded-md border border-rule bg-ink py-1 shadow-lg"
        >
          {LINKS.map((l) => (
            <li key={l.to}>
              <Link
                to={l.to}
                onClick={() => setOpen(false)}
                className="flex min-h-11 items-center px-4 text-sm hover:bg-slate aria-[current=page]:text-marigold"
              >
                {l.label}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
