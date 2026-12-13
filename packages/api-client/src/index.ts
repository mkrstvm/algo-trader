// Hand-written stub. From M4 this package is generated from the API's OpenAPI schema.

export type Health = { status: "ok" | "error"; database: "ok" | "unreachable" };

/** GET /api/health. Resolves for 200 and 503 (both carry a Health body); throws otherwise. */
export async function getHealth(fetchFn: typeof fetch = fetch): Promise<Health> {
  const res = await fetchFn("/api/health", { headers: { Accept: "application/json" } });
  if (res.status !== 200 && res.status !== 503) {
    throw new Error(`Unexpected status ${res.status}`);
  }
  return (await res.json()) as Health;
}
