"use client";

// Forecast views for one location: day ribbons with plain verdicts, the WBGT curve, and the
// table of every hour.

import { useMemo, useState } from "react";
import type { Forecast, Hour } from "@/lib/api";
import {
  STATUS,
  WBGT_CAUTION,
  WBGT_LIMIT,
  describeReason,
  formatDay,
  formatDayHour,
  formatHour,
  formatNumber,
  qatarDate,
} from "@/lib/format";
import { RAMP, heatCss } from "@/lib/heat";
import { describeDay } from "@/lib/verdict";

export function StaleBanner({ forecast }: { forecast: Forecast }) {
  if (!forecast.stale) return null;
  return (
    <p role="alert" className="rounded-md border-l-4 border-caution bg-caution/15 p-3">
      This forecast is more than 18 hours old because a scheduled refresh was missed. Treat it
      with extra care.
    </p>
  );
}

const HOURS = Array.from({ length: 24 }, (_, i) => i);

/** One row per day: 24 hour cells coloured by status, then the day's verdict in words. */
export function DayRibbons({ forecast }: { forecast: Forecast }) {
  const byDay = useMemo(() => {
    const m = new Map<string, Map<number, Hour>>();
    for (const h of forecast.hours) {
      const d = qatarDate(h.time);
      if (!m.has(d)) m.set(d, new Map());
      m.get(d)!.set(Number(formatHour(h.time).slice(0, 2)), h);
    }
    return m;
  }, [forecast.hours]);

  return (
    <div className="space-y-6">
      {forecast.days.map((day) => {
        const hours = byDay.get(day.date) ?? new Map<number, Hour>();
        return (
          <section key={day.date} aria-labelledby={`d-${day.date}`} className="grid gap-x-6 gap-y-2 md:grid-cols-[8rem_1fr]">
            <h3 id={`d-${day.date}`} className="font-condensed text-2xl leading-none font-semibold">
              {formatDay(day.date)}
            </h3>
            <div>
              <div className="grid grid-cols-24 gap-[2px]" role="list" aria-label={`Hours on ${formatDay(day.date)}`}>
                {HOURS.map((hr) => {
                  const h = hours.get(hr);
                  const banned = h?.reasons.includes("summer_midday_ban");
                  return (
                    <div
                      key={hr}
                      role="listitem"
                      title={h ? `${formatHour(h.time)}: ${STATUS[h.status].label}, WBGT ${formatNumber(h.wbgt)} °C` : `${String(hr).padStart(2, "0")}:00: no forecast`}
                      className="relative flex h-11 items-end justify-center overflow-hidden rounded-[3px] pb-0.5"
                      style={{ background: h ? STATUS[h.status].colour : "rgb(13 53 64 / 0.07)" }}
                    >
                      {banned && <span className="ban-hatch absolute inset-0" />}
                      {h?.wbgt != null && (
                        <span className="relative hidden font-condensed text-[11px] font-semibold text-white lg:block">
                          {Math.round(h.wbgt)}
                        </span>
                      )}
                      <span className="sr-only">{h ? `${formatHour(h.time)} ${STATUS[h.status].label}` : "no forecast"}</span>
                    </div>
                  );
                })}
              </div>
              <div className="mt-1 grid grid-cols-24 text-[11px] text-ink-soft" aria-hidden>
                {HOURS.map((hr) => (
                  <span key={hr}>{hr % 6 === 0 ? `${String(hr).padStart(2, "0")}:00` : ""}</span>
                ))}
              </div>
              <p className="mt-2 max-w-[70ch] text-[17px]">{describeDay(day.date, forecast.hours)}</p>
              {day.peak_wbgt !== null && day.peak_time && (
                <p className="text-ink-soft">
                  Hottest at {formatHour(day.peak_time)}, {formatNumber(day.peak_wbgt)} °C WBGT.
                </p>
              )}
            </div>
          </section>
        );
      })}
    </div>
  );
}

/** WBGT through the forecast as a curve whose fill shows the heat colour at each height. */
export function HeatCurve({ hours }: { hours: Hour[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 1000;
  const H = 260;
  const pad = { l: 40, r: 12, t: 16, b: 28 };
  const lo = 14;
  const hi = Math.max(36, ...hours.map((h) => (h.wbgt ?? 0) + 1));
  const x = (i: number) => pad.l + (i / Math.max(hours.length - 1, 1)) * (W - pad.l - pad.r);
  const y = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - (v - lo) / (hi - lo));
  const base = H - pad.b;

  const pts = hours.map((h, i) => (h.wbgt === null ? null : ([x(i), y(h.wbgt)] as const)));
  const path = pts.reduce((d, p, i) => (p ? `${d}${d && pts[i - 1] ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}` : d), "");
  const first = pts.findIndex(Boolean);
  const last = pts.length - 1 - [...pts].reverse().findIndex(Boolean);
  const area = first >= 0 ? `${path}L${x(last)},${base}L${x(first)},${base}Z` : "";
  const ticks = [15, 20, 25, 30, 35].filter((t) => t < hi);
  const h = hover !== null ? hours[hover] : null;

  return (
    <figure className="relative">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="h-auto w-full touch-none"
        role="img"
        aria-label={`WBGT over the next ${hours.length} hours, with the ${WBGT_CAUTION} and ${WBGT_LIMIT} °C lines`}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const fx = ((e.clientX - r.left) / r.width) * W;
          const i = Math.round(((fx - pad.l) / (W - pad.l - pad.r)) * (hours.length - 1));
          setHover(i >= 0 && i < hours.length ? i : null);
        }}
        onPointerLeave={() => setHover(null)}
      >
        <defs>
          <linearGradient id="heatfill" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1={y(hi)} y2={y(lo)}>
            {[...RAMP].reverse().map(([v, c]) => (
              <stop key={v} offset={Math.min(1, Math.max(0, (hi - v) / (hi - lo)))} stopColor={`rgb(${c.join(" ")})`} />
            ))}
          </linearGradient>
        </defs>
        {/* Night hours, 19:00 to 05:00, shaded. */}
        {hours.map((hh, i) => {
          const hr = Number(formatHour(hh.time).slice(0, 2));
          return hr < 5 || hr >= 19 ? (
            <rect key={hh.time} x={x(i) - (W - pad.l - pad.r) / hours.length / 2} y={pad.t} width={(W - pad.l - pad.r) / hours.length} height={base - pad.t} fill="#0D3540" opacity={0.05} />
          ) : null;
        })}
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#0D3540" strokeOpacity={0.08} />
            <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" fontSize={12} fill="#4B6A72">
              {t}
            </text>
          </g>
        ))}
        <path d={area} fill="url(#heatfill)" opacity={0.9} />
        <path d={path} fill="none" stroke="#0D3540" strokeWidth={2} strokeLinejoin="round" />
        {[
          { v: WBGT_CAUTION, c: "#8A5A00", label: `take care above ${WBGT_CAUTION}` },
          { v: WBGT_LIMIT, c: STATUS.stop.colour, label: `stop above ${WBGT_LIMIT} °C` },
        ].map(({ v, c, label }) => (
          <g key={v}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} stroke={c} strokeWidth={1.5} strokeDasharray="6 4" />
            <text x={W - pad.r} y={y(v) - 5} textAnchor="end" fontSize={12} fill={c} fontWeight={600}>
              {label}
            </text>
          </g>
        ))}
        {hours.map((hh, i) =>
          i > 0 && qatarDate(hh.time) !== qatarDate(hours[i - 1].time) ? (
            <g key={hh.time}>
              <line x1={x(i)} x2={x(i)} y1={pad.t} y2={base} stroke="#0D3540" strokeOpacity={0.35} />
              <text x={x(i) + 4} y={H - 8} fontSize={12} fill="#0D3540" fontWeight={600}>
                {formatDay(hh.time)}
              </text>
            </g>
          ) : null,
        )}
        {h && hover !== null && h.wbgt !== null && (
          <g>
            <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={base} stroke="#0D3540" strokeWidth={1} />
            <circle cx={x(hover)} cy={y(h.wbgt)} r={5} fill="#fff" stroke="#0D3540" strokeWidth={2} />
          </g>
        )}
      </svg>
      {h && hover !== null && (
        <figcaption
          className="pointer-events-none absolute top-0 rounded bg-ink px-2 py-1 text-sm whitespace-nowrap text-white"
          style={{ left: `${(x(hover) / W) * 100}%`, transform: hover > hours.length / 2 ? "translateX(-105%)" : "translateX(8px)" }}
        >
          {formatDayHour(h.time)}: <strong className="font-condensed text-base">{formatNumber(h.wbgt)} °C</strong>, {STATUS[h.status].label.toLowerCase()}
        </figcaption>
      )}
    </figure>
  );
}

export function HourTable({ hours }: { hours: Hour[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-[15px]">
        <thead className="text-ink-soft">
          <tr className="border-b border-rule">
            <th className="py-2 pr-4 font-medium">Time</th>
            <th className="py-2 pr-4 font-medium">Status</th>
            <th className="py-2 pr-4 text-right font-medium">WBGT °C</th>
            <th className="py-2 pr-4 text-right font-medium">Air °C</th>
            <th className="py-2 pr-4 text-right font-medium">Humidity %</th>
            <th className="py-2 pr-4 text-right font-medium">Wind m/s</th>
            <th className="py-2 pr-4 text-right font-medium">Dust µg/m³</th>
            <th className="py-2 font-medium">Why</th>
          </tr>
        </thead>
        <tbody>
          {hours.map((h) => (
            <tr key={h.time} className="border-b border-rule/50">
              <td className="py-1.5 pr-4 whitespace-nowrap">{formatDayHour(h.time)}</td>
              <td className="py-1.5 pr-4">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: STATUS[h.status].colour }} aria-hidden />
                  {STATUS[h.status].label}
                </span>
              </td>
              <td className="py-1.5 pr-4 text-right">
                <span className="inline-block h-2.5 w-2.5 rounded-sm align-middle" style={{ background: heatCss(h.wbgt) }} aria-hidden />{" "}
                {formatNumber(h.wbgt)}
              </td>
              <td className="py-1.5 pr-4 text-right">{formatNumber(h.temperature)}</td>
              <td className="py-1.5 pr-4 text-right">{formatNumber(h.humidity, 0)}</td>
              <td className="py-1.5 pr-4 text-right">{formatNumber(h.wind)}</td>
              <td className="py-1.5 pr-4 text-right">{formatNumber(h.dust, 0)}</td>
              <td className="py-1.5 text-ink-soft">{h.reasons.map(describeReason).join("; ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ForecastView({ forecast, place }: { forecast: Forecast; place: string }) {
  const g = forecast.grid_point;
  if (forecast.hours.length === 0) {
    return <p className="text-ink-soft">There&apos;s no forecast stored for this location yet. It refreshes every 6 hours.</p>;
  }
  const first = forecast.days[0];
  return (
    <div className="space-y-10">
      <div className="space-y-3">
        <StaleBanner forecast={forecast} />
        <p className="font-condensed text-[2rem] leading-tight font-semibold md:text-[2.6rem]">
          {formatDay(first.date)} at {place}: {describeDay(first.date, forecast.hours)}
        </p>
        <p className="text-ink-soft">
          Forecast for the grid point {g.distance_km.toFixed(1)} km away ({g.lat.toFixed(2)}° N, {g.lon.toFixed(2)}° E)
          {forecast.issued_at && <>, issued {formatDayHour(forecast.issued_at)} Qatar time</>}.
        </p>
      </div>

      <DayRibbons forecast={forecast} />

      <section>
        <h2 className="mb-3 font-condensed text-2xl font-semibold">WBGT hour by hour</h2>
        <HeatCurve hours={forecast.hours} />
      </section>

      <details className="rounded-lg border border-rule bg-white/60 p-4">
        <summary className="cursor-pointer font-medium">Every hour in a table, with temperature, humidity, wind and dust</summary>
        <div className="mt-3">
          <HourTable hours={forecast.hours} />
        </div>
      </details>
    </div>
  );
}
