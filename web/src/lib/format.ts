// Display helpers. Every time is shown in Qatar time, whatever the viewer's own time zone,
// because the rules (the midday ban) are defined in Qatar time.

import type { Status } from "./api";

export const QATAR_TZ = "Asia/Qatar";
export const WBGT_LIMIT = 32.1;
export const WBGT_CAUTION = 30.1;

const hourFmt = new Intl.DateTimeFormat("en-GB", {
  timeZone: QATAR_TZ,
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const dayFmt = new Intl.DateTimeFormat("en-GB", {
  timeZone: QATAR_TZ,
  weekday: "short",
  day: "numeric",
  month: "short",
});
const dateKeyFmt = new Intl.DateTimeFormat("en-CA", { timeZone: QATAR_TZ }); // YYYY-MM-DD

/** "13:00" in Qatar time. */
export function formatHour(iso: string): string {
  return hourFmt.format(new Date(iso));
}

/** "Thu 10 Dec" for an ISO time (Qatar date) or a bare "2026-12-10" date. */
export function formatDay(isoOrDate: string): string {
  const d = /^\d{4}-\d{2}-\d{2}$/.test(isoOrDate)
    ? new Date(`${isoOrDate}T12:00:00+03:00`)
    : new Date(isoOrDate);
  return dayFmt.format(d);
}

/** "Thu 10 Dec, 13:00" */
export function formatDayHour(iso: string): string {
  return `${formatDay(iso)}, ${formatHour(iso)}`;
}

/** Qatar calendar date of an instant, "2026-12-10". */
export function qatarDate(iso: string): string {
  return dateKeyFmt.format(new Date(iso));
}

/**
 * A safe window within one day: "05:00–10:00", "04:00–24:00" when it runs to midnight,
 * or "all day". Same wording as the backend's format_window.
 */
export function formatWindow(day: string, start: string, end: string): string {
  const runsPastDay = qatarDate(end) > day;
  if (formatHour(start) === "00:00" && runsPastDay) return "all day";
  return `${formatHour(start)}–${runsPastDay ? "24:00" : formatHour(end)}`;
}

export function formatNumber(v: number | null | undefined, digits = 1): string {
  return v === null || v === undefined ? "–" : v.toFixed(digits);
}

// `colour` fills cells and dots; `ink` is the darker shade for status words on light
// backgrounds, so text keeps at least 4.5:1 contrast.
export const STATUS: Record<Status, { label: string; colour: string; ink: string; text: string }> = {
  safe: { label: "Safe", colour: "#00843d", ink: "#006b32", text: "Normal outdoor work." },
  caution: {
    label: "Caution",
    colour: "#f2a900",
    ink: "#8a5a00",
    text: "Close to the limit: extra water, shade and rest breaks.",
  },
  stop: { label: "Stop", colour: "#c8102e", ink: "#b00d28", text: "Outdoor work must stop." },
};

const REASONS: Record<string, string> = {
  summer_midday_ban: "Summer midday ban (1 Jun–15 Sep, 10:00–15:30)",
  wbgt_over_limit: `WBGT above ${WBGT_LIMIT} °C`,
  wbgt_near_limit: `WBGT between ${WBGT_CAUTION} and ${WBGT_LIMIT} °C`,
  wbgt_missing: "No WBGT for this hour, treat with care",
};

export function describeReason(code: string): string {
  return REASONS[code] ?? code.replaceAll("_", " ");
}
