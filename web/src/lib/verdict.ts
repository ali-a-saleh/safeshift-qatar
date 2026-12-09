// Turn hourly statuses into the short plain-language verdicts the site leads with.

import type { Hour, Status } from "./api";
import { formatHour, qatarDate } from "./format";

export type Run = { status: Status; start: string; end: string; hours: number };

const HOUR_MS = 3_600_000;

/** Consecutive hours with the same status. A gap in the data ends a run. */
export function runs(hours: Hour[]): Run[] {
  const out: Run[] = [];
  for (const h of hours) {
    const t = new Date(h.time).getTime();
    const last = out[out.length - 1];
    if (last && last.status === h.status && new Date(last.end).getTime() === t) {
      last.end = new Date(t + HOUR_MS).toISOString();
      last.hours += 1;
    } else {
      out.push({ status: h.status, start: h.time, end: new Date(t + HOUR_MS).toISOString(), hours: 1 });
    }
  }
  return out;
}

/** "05:00–10:00", with 24:00 for a run that ends at midnight of `day`. */
export function span(day: string, r: { start: string; end: string }): string {
  const end = qatarDate(r.end) > day ? "24:00" : formatHour(r.end);
  return `${formatHour(r.start)}–${end}`;
}

function list(parts: string[]): string {
  if (parts.length <= 1) return parts.join("");
  return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

const VERB: Record<Status, string> = { safe: "Work", caution: "Take care", stop: "Stop" };

/**
 * One sentence per status, in the order work, take care, stop. For example
 * "Work 00:00–11:00 and 14:00–24:00. Take care 11:00–12:00. Stop 12:00–14:00."
 */
export function describeDay(day: string, hours: Hour[]): string {
  const rs = runs(hours.filter((h) => qatarDate(h.time) === day));
  if (rs.length === 0) return "No forecast for this day.";
  if (rs.length === 1 && rs[0].hours >= 24) {
    return rs[0].status === "safe" ? "Safe to work all day." : `${VERB[rs[0].status]} all day.`;
  }
  return (["safe", "caution", "stop"] as Status[])
    .map((s) => {
      const spans = rs.filter((r) => r.status === s).map((r) => span(day, r));
      return spans.length ? `${VERB[s]} ${list(spans)}.` : "";
    })
    .filter(Boolean)
    .join(" ");
}

/** The headline for the whole country at one hour. Status codes: 0 safe, 1 caution, 2 stop. */
export function countryVerdict(status: number[], ban: boolean): { headline: string; level: Status } {
  const n = status.length || 1;
  const stop = status.filter((s) => s === 2).length;
  const caution = status.filter((s) => s === 1).length;
  const pct = (k: number) => Math.max(1, Math.round((100 * k) / n));
  if (ban) return { headline: "Midday ban: outdoor work stops everywhere", level: "stop" };
  if (stop === n) return { headline: "Stop outdoor work across Qatar", level: "stop" };
  if (stop > 0) return { headline: `Stop work across ${pct(stop)}% of Qatar`, level: "stop" };
  if (caution > 0) return { headline: `Take care across ${pct(caution)}% of Qatar`, level: "caution" };
  return { headline: "Safe to work across Qatar", level: "safe" };
}

export const STATUS_CODE: Status[] = ["safe", "caution", "stop"];
