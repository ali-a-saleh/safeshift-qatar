// The map's data, served from this site's cache.
//
// The API runs on a free plan that sleeps when idle and takes about a minute to wake. This
// handler is prerendered and refreshed in the background (every 15 minutes at most), so map
// visitors always get the last good copy instantly, and each refresh wakes the API.

import { cacheLife } from "next/cache";

const API = (process.env.API_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

type Result = { ok: true; body: unknown } | { ok: false; status: number };

async function series(): Promise<Result> {
  "use cache";
  try {
    const res = await fetch(`${API}/map/series`, { signal: AbortSignal.timeout(90_000) });
    if (!res.ok) throw new Error(`API answered ${res.status}`);
    const body = await res.json();
    cacheLife({ stale: 300, revalidate: 900, expire: 7 * 86_400 });
    return { ok: true, body };
  } catch {
    // Don't hold on to a failure: try again within a minute.
    cacheLife({ stale: 30, revalidate: 60, expire: 300 });
    return { ok: false, status: 503 };
  }
}

export async function GET() {
  const r = await series();
  if (!r.ok) {
    return Response.json({ detail: "The forecast server is starting up. Try again in a minute." }, { status: r.status });
  }
  return Response.json(r.body);
}
