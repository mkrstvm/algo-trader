import { useSyncExternalStore } from "react";

/** The computer layout starts at 1024 px wide; below that the phone layout is used. */
export const WIDE_QUERY = "(min-width: 1024px)";

function subscribe(onChange: () => void): () => void {
  if (typeof window.matchMedia !== "function") return () => {};
  const media = window.matchMedia(WIDE_QUERY);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}

function snapshot(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia(WIDE_QUERY).matches;
}

/** True on a computer-sized screen. False when matchMedia is missing (tests, old browsers). */
export function useIsWide(): boolean {
  return useSyncExternalStore(subscribe, snapshot, () => false);
}
