"use client";

// Saved sites, each with today's 24-hour ribbon and verdict so a supervisor can see every
// site's day at a glance.

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, api, type Forecast, type Site } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { STATUS, formatDay, formatHour, qatarDate } from "@/lib/format";
import { describeDay } from "@/lib/verdict";
import { CalendarAlerts, NextWarning } from "./calendar-alerts";

function TodayRibbon({ forecast }: { forecast: Forecast }) {
  const day = forecast.days[0]?.date;
  if (!day) return <p className="text-ink-soft">No forecast stored yet.</p>;
  const byHour = new Map(
    forecast.hours.filter((h) => qatarDate(h.time) === day).map((h) => [Number(formatHour(h.time).slice(0, 2)), h]),
  );
  return (
    <div>
      <div className="grid grid-cols-24 gap-[2px]" aria-hidden>
        {Array.from({ length: 24 }, (_, hr) => {
          const h = byHour.get(hr);
          return (
            <div
              key={hr}
              className="relative h-5 overflow-hidden rounded-[2px]"
              style={{ background: h ? STATUS[h.status].colour : "rgb(13 53 64 / 0.07)" }}
            >
              {h?.reasons.includes("summer_midday_ban") && <span className="ban-hatch absolute inset-0" />}
            </div>
          );
        })}
      </div>
      <p className="mt-2">
        <span className="font-medium">{formatDay(day)}:</span> {describeDay(day, forecast.hours)}
      </p>
    </div>
  );
}

export function Sites() {
  const { token, user, ready } = useAuth();
  const [sites, setSites] = useState<Site[] | null>(null);
  const [forecasts, setForecasts] = useState<Record<number, Forecast | "error">>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user || !token) return;
    let live = true;
    api
      .sites(token)
      .then((list) => {
        if (!live) return;
        setSites(list);
        for (const s of list) {
          api
            .forecast(s.lat, s.lon)
            .then((f) => live && setForecasts((m) => ({ ...m, [s.id]: f })))
            .catch(() => live && setForecasts((m) => ({ ...m, [s.id]: "error" })));
        }
      })
      .catch((err) => live && setError(err instanceof ApiError ? err.message : "Couldn't load your sites."));
    return () => {
      live = false;
    };
  }, [user, token]);

  if (!ready) return <p className="text-ink-soft">Loading…</p>;
  if (!user) {
    return (
      <div className="rounded-lg border border-rule bg-white/70 p-6">
        <p className="text-lg">Save your work sites to see every site&apos;s day on one page.</p>
        <Link href="/login?next=/sites" className="mt-4 inline-block rounded-md bg-ink px-4 py-2 font-medium text-white hover:bg-ink/90">
          Log in or create an account
        </Link>
      </div>
    );
  }
  if (error) {
    return (
      <p role="alert" className="border-l-4 border-stop bg-stop/10 p-3">
        {error}
      </p>
    );
  }
  if (!sites) return <p className="text-ink-soft">Loading your sites…</p>;
  if (sites.length === 0) {
    return (
      <div className="rounded-lg border border-rule bg-white/70 p-6">
        <p className="text-lg">You haven&apos;t saved any sites yet.</p>
        <p className="mt-1 text-ink-soft">Open the planner, choose a location and save it with a name.</p>
        <Link href="/plan" className="mt-4 inline-block rounded-md bg-ink px-4 py-2 font-medium text-white hover:bg-ink/90">
          Plan a site
        </Link>
      </div>
    );
  }
  return (
    <div className="space-y-5">
    <NextWarning sites={sites} forecasts={forecasts} />
    <ul className="divide-y divide-rule border-y border-rule">
      {sites.map((s) => {
        const f = forecasts[s.id];
        return (
          <li key={s.id} className="grid gap-4 py-5 md:grid-cols-[14rem_1fr_auto] md:items-start">
            <div>
              <h2 className="font-condensed text-2xl leading-tight font-semibold">{s.name}</h2>
              <p className="text-sm text-ink-soft">
                {s.lat.toFixed(3)}° N, {s.lon.toFixed(3)}° E
              </p>
            </div>
            <div className="min-w-0">
              {f === undefined && <p className="text-ink-soft">Loading today&apos;s forecast…</p>}
              {f === "error" && <p className="text-stop">Couldn&apos;t load this site&apos;s forecast.</p>}
              {f && f !== "error" && <TodayRibbon forecast={f} />}
              {token && (
                <CalendarAlerts
                  site={s}
                  token={token}
                  onReset={(updated) => setSites((list) => list?.map((x) => (x.id === updated.id ? updated : x)) ?? null)}
                />
              )}
            </div>
            <div className="flex items-center gap-3">
              <Link
                href={`/plan?lat=${s.lat}&lon=${s.lon}&site=${encodeURIComponent(s.name)}`}
                className="rounded-md bg-ink px-3 py-1.5 font-medium text-white hover:bg-ink/90"
              >
                Open forecast
              </Link>
              <button
                type="button"
                className="text-sm text-stop underline"
                onClick={async () => {
                  if (!token) return;
                  try {
                    await api.deleteSite(token, s.id);
                    setSites((list) => list?.filter((x) => x.id !== s.id) ?? null);
                  } catch (err) {
                    setError(err instanceof ApiError ? err.message : "Couldn't delete the site.");
                  }
                }}
              >
                Delete<span className="sr-only"> {s.name}</span>
              </button>
            </div>
          </li>
        );
      })}
    </ul>
    </div>
  );
}
