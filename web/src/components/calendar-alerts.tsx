"use client";

// Calendar alerts for one saved site: a private feed of upcoming caution and stop periods
// that phones and calendar apps subscribe to. The phone's own calendar does the notifying.

import { useState } from "react";
import { API_URL, ApiError, request, type Forecast, type Site } from "@/lib/api";
import { STATUS, formatDayHour, formatHour, qatarDate } from "@/lib/format";
import { runs } from "@/lib/verdict";

export function feedUrl(token: string): string {
  return `${API_URL}/calendar/${token}.ics`;
}

/** The same feed opened with the webcal: scheme, which calendar apps treat as "subscribe". */
export function webcalUrl(token: string): string {
  return feedUrl(token).replace(/^https?:\/\//, "webcal://");
}

export function googleCalendarUrl(token: string): string {
  return `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcalUrl(token))}`;
}

export function CalendarAlerts({
  site,
  token,
  onReset,
}: {
  site: Site;
  token: string;
  onReset: (updated: Site) => void;
}) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  return (
    <div className="mt-3">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="text-sm font-medium underline"
      >
        {open ? "Hide calendar alerts" : "Get alerts in your calendar"}
      </button>
      {open && (
        <div className="mt-2 rounded-md border border-rule bg-white p-4 text-[15px]">
          <p className="max-w-[60ch] text-ink-soft">
            Subscribe once and every caution or stop period at {site.name} appears in your
            calendar, with a reminder an hour before each stop. It updates every few hours.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <a href={webcalUrl(site.calendar_token)} className="rounded-md bg-ink px-3 py-1.5 font-medium text-white hover:bg-ink/90">
              Subscribe on this device
            </a>
            <a
              href={googleCalendarUrl(site.calendar_token)}
              target="_blank"
              rel="noreferrer"
              className="rounded-md border border-ink/25 px-3 py-1.5 font-medium hover:border-ink"
            >
              Add to Google Calendar
            </a>
            <button
              type="button"
              className="rounded-md border border-ink/25 px-3 py-1.5 font-medium hover:border-ink"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(feedUrl(site.calendar_token));
                  setCopied(true);
                } catch {
                  setError("Couldn't copy. Long-press the subscribe button to copy its link.");
                }
              }}
            >
              {copied ? "Link copied" : "Copy link"}
            </button>
          </div>
          <p className="mt-3 text-sm text-ink-soft">
            Anyone with this link can see this site&apos;s warnings, so share it only with your team.{" "}
            {confirming ? (
              <span className="inline-flex flex-wrap items-center gap-2">
                The old link will stop working.
                <button
                  type="button"
                  className="font-medium text-stop underline"
                  onClick={async () => {
                    setError(null);
                    try {
                      const updated = await request<Site>(`/sites/${site.id}/calendar/reset`, { token, method: "POST" });
                      onReset(updated);
                      setCopied(false);
                    } catch (err) {
                      setError(err instanceof ApiError ? err.message : "Couldn't reset the link.");
                    } finally {
                      setConfirming(false);
                    }
                  }}
                >
                  Reset now
                </button>
                <button type="button" className="underline" onClick={() => setConfirming(false)}>
                  Keep it
                </button>
              </span>
            ) : (
              <button type="button" className="underline" onClick={() => setConfirming(true)}>
                Reset link
              </button>
            )}
          </p>
          {error && (
            <p role="alert" className="mt-2 text-stop">
              {error}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** The soonest caution or stop period across all the user's sites, in one sentence. */
export function NextWarning({ sites, forecasts }: { sites: Site[]; forecasts: Record<number, Forecast | "error"> }) {
  const loaded = sites.filter((s) => forecasts[s.id] && forecasts[s.id] !== "error");
  if (loaded.length === 0) return null;
  const next = loaded
    .flatMap((s) => runs((forecasts[s.id] as Forecast).hours.filter((h) => h.status !== "safe")).map((r) => ({ site: s, run: r })))
    .sort((a, b) => a.run.start.localeCompare(b.run.start))[0];
  if (!next) {
    return (
      <p className="rounded-md border-l-4 border-safe bg-safe/10 p-3 text-lg">
        No caution or stop hours at your sites in the whole forecast.
      </p>
    );
  }
  const { site, run } = next;
  const sameDay = qatarDate(run.start) === qatarDate(new Date(new Date(run.end).getTime() - 1).toISOString());
  return (
    <p
      className="rounded-md border-l-4 p-3 text-lg"
      style={{ borderColor: STATUS[run.status].colour, background: `${STATUS[run.status].colour}1a` }}
    >
      <span className="font-semibold" style={{ color: STATUS[run.status].ink }}>
        Next warning: {run.status === "stop" ? "stop work" : "take care"}
      </span>{" "}
      at {site.name}, {formatDayHour(run.start)}–{sameDay ? formatHour(run.end).replace(/^00:00$/, "24:00") : formatDayHour(run.end)}.
    </p>
  );
}
