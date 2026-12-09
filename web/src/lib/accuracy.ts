// The forecast-correction report served by the API at /accuracy (backend/src/safeshift/ml).
// The report is free-form JSON on the API side, so its shape is written out here.

import { cacheLife } from "next/cache";

export type Errors = { mae: number; bias: number; rmse: number };
export type Variant = {
  temperature: Errors;
  dewpoint: Errors;
  wbgt: Errors;
  status: {
    accuracy: number;
    stop_hours: number;
    missed_stop: number;
    false_stop: number;
    missed_caution_or_stop: number;
    /** rows: observed safe/caution/stop; columns: forecast safe/caution/stop */
    confusion: number[][];
  };
  wbgt_bias_by_hour: Record<string, number>;
};
export type VariantName = "raw" | "hourly_bias" | "boosted" | "deployed";
export type Report = {
  train: { rows: number; start: string | null; end: string | null };
  test: { rows: number; start: string; end: string };
  stations: string[];
  rule: string;
  variants?: Partial<Record<VariantName, Variant>>;
  finished_at?: string;
};
export type Accuracy = { created_at: string; deployed: boolean; reason: string; report: Report };

export const VARIANT_LABEL: Record<VariantName, string> = {
  raw: "Raw forecast",
  hourly_bias: "Average error by hour of day",
  boosted: "Gradient boosting on temperature and dewpoint",
  deployed: "Higher of raw and gradient boosting",
};

const API = (process.env.API_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** Latest run, cached by the site for an hour (the correction retrains every 6 hours). */
export async function getAccuracy(): Promise<Accuracy | null> {
  "use cache";
  try {
    const res = await fetch(`${API}/accuracy`, { signal: AbortSignal.timeout(90_000) });
    if (!res.ok) throw new Error(`API answered ${res.status}`);
    cacheLife({ stale: 300, revalidate: 3600, expire: 7 * 86_400 });
    return (await res.json()) as Accuracy;
  } catch {
    cacheLife({ stale: 30, revalidate: 60, expire: 300 });
    return null;
  }
}

export const pct = (part: number, whole: number) => (whole ? Math.round((100 * part) / whole) : 0);
