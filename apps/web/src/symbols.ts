/** Yahoo symbol → NSE symbol: "RELIANCE.NS" → "RELIANCE". An index ("^NSEI") is unchanged. */
export function nseSymbol(s: string): string {
  return s.endsWith(".NS") ? s.slice(0, -3) : s;
}
