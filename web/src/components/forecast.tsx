// Forecast views shared by the planner and saved sites: day cards, hourly chart, hourly table.

import type { Day, Forecast, Hour } from "@/lib/api";
import {
  STATUS,
  WBGT_CAUTION,
  WBGT_LIMIT,
  describeReason,
  formatDay,
  formatDayHour,
  formatHour,
  formatNumber,
  formatWindow,
  qatarDate,
} from "@/lib/format";
import { StatusBadge } from "./status";

export function StaleBanner({ forecast }: { forecast: Forecast }) {
  if (!forecast.stale) return null;
  return (
    <p role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
      This forecast is more than 18 hours old because a scheduled refresh was missed. Treat it
      with extra care.
    </p>
  );
}

export function DayCard({ day }: { day: Day }) {
  const total = day.safe_hours + day.caution_hours + day.stop_hours;
  const parts = [
    { key: "safe", n: day.safe_hours },
    { key: "caution", n: day.caution_hours },
    { key: "stop", n: day.stop_hours },
  ] as const;
  const w = day.longest_safe_window;
  return (
    <article className="rounded-lg border border-neutral-200 p-4 dark:border-neutral-800">
      <h3 className="font-semibold">{formatDay(day.date)}</h3>
      <div className="mt-2 flex h-2.5 overflow-hidden rounded-full bg-neutral-100" aria-hidden>
        {parts.map((p) =>
          p.n ? (
            <div key={p.key} style={{ width: `${(100 * p.n) / total}%`, backgroundColor: STATUS[p.key].colour }} />
          ) : null,
        )}
      </div>
      <p className="mt-2 text-sm text-neutral-600 dark:text-neutral-400">
        {day.safe_hours} safe · {day.caution_hours} caution · {day.stop_hours} stop
        <span className="text-neutral-400"> (of {total} forecast hours)</span>
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
        <div>
          <dt className="text-neutral-500">Best safe window</dt>
          <dd className="font-medium">{w ? formatWindow(day.date, w.start, w.end) : "none"}</dd>
        </div>
        <div>
          <dt className="text-neutral-500">Peak WBGT</dt>
          <dd className="font-medium">
            {day.peak_wbgt === null ? "–" : `${formatNumber(day.peak_wbgt)} °C`}
            {day.peak_time && <span className="text-neutral-500"> at {formatHour(day.peak_time)}</span>}
          </dd>
        </div>
      </dl>
    </article>
  );
}

/**
 * Bar per hour, height = WBGT, colour = status. Dashed lines mark the caution band and the
 * 32.1 °C limit. Plain SVG keeps the bundle small and needs no chart library.
 */
export function HourlyChart({ hours }: { hours: Hour[] }) {
  const W = 960;
  const H = 220;
  const pad = { l: 36, r: 8, t: 10, b: 26 };
  const lo = 10;
  const hi = Math.max(36, ...hours.map((h) => h.wbgt ?? 0)) + 1;
  const y = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - (v - lo) / (hi - lo));
  const step = (W - pad.l - pad.r) / Math.max(hours.length, 1);
  const ticks = [15, 20, 25, 30, 35].filter((t) => t < hi);

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className="h-auto w-full"
      role="img"
      aria-label={`WBGT for the next ${hours.length} hours, coloured by status`}
    >
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="currentColor" strokeOpacity={0.08} />
          <text x={pad.l - 6} y={y(t) + 4} textAnchor="end" fontSize={11} fill="currentColor" opacity={0.6}>
            {t}
          </text>
        </g>
      ))}
      {[WBGT_CAUTION, WBGT_LIMIT].map((v) => (
        <line
          key={v}
          x1={pad.l}
          x2={W - pad.r}
          y1={y(v)}
          y2={y(v)}
          stroke={v === WBGT_LIMIT ? STATUS.stop.colour : STATUS.caution.colour}
          strokeDasharray="4 3"
        />
      ))}
      <text x={W - pad.r} y={y(WBGT_LIMIT) - 4} textAnchor="end" fontSize={11} fill={STATUS.stop.colour}>
        limit {WBGT_LIMIT} °C
      </text>
      {hours.map((h, i) => {
        const x = pad.l + i * step;
        const v = h.wbgt;
        const newDay = i > 0 && qatarDate(h.time) !== qatarDate(hours[i - 1].time);
        return (
          <g key={h.time}>
            {newDay && <line x1={x} x2={x} y1={pad.t} y2={H - pad.b} stroke="currentColor" strokeOpacity={0.25} />}
            {v === null ? (
              <rect x={x + step * 0.15} y={H - pad.b - 4} width={step * 0.7} height={4} fill="#999">
                <title>{`${formatDayHour(h.time)}: no WBGT`}</title>
              </rect>
            ) : (
              <rect
                x={x + step * 0.15}
                y={y(v)}
                width={step * 0.7}
                height={Math.max(H - pad.b - y(v), 1)}
                fill={STATUS[h.status].colour}
              >
                <title>{`${formatDayHour(h.time)}: WBGT ${v.toFixed(1)} °C, ${STATUS[h.status].label}`}</title>
              </rect>
            )}
            {(formatHour(h.time) === "00:00" || formatHour(h.time) === "12:00") && (
              <text x={x} y={H - 8} fontSize={11} fill="currentColor" opacity={0.6}>
                {formatHour(h.time) === "00:00" ? formatDay(h.time) : "12:00"}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

export function HourTable({ hours }: { hours: Hour[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-neutral-500">
          <tr>
            <th className="py-2 pr-4 font-medium">Time (Qatar)</th>
            <th className="py-2 pr-4 font-medium">Status</th>
            <th className="py-2 pr-4 font-medium">WBGT °C</th>
            <th className="py-2 pr-4 font-medium">Air °C</th>
            <th className="py-2 pr-4 font-medium">Humidity %</th>
            <th className="py-2 pr-4 font-medium">Wind m/s</th>
            <th className="py-2 pr-4 font-medium">Dust µg/m³</th>
            <th className="py-2 font-medium">Why</th>
          </tr>
        </thead>
        <tbody>
          {hours.map((h) => (
            <tr key={h.time} className="border-t border-neutral-100 dark:border-neutral-800">
              <td className="py-1.5 pr-4 whitespace-nowrap">{formatDayHour(h.time)}</td>
              <td className="py-1.5 pr-4">
                <StatusBadge status={h.status} />
              </td>
              <td className="py-1.5 pr-4 tabular-nums">{formatNumber(h.wbgt)}</td>
              <td className="py-1.5 pr-4 tabular-nums">{formatNumber(h.temperature)}</td>
              <td className="py-1.5 pr-4 tabular-nums">{formatNumber(h.humidity, 0)}</td>
              <td className="py-1.5 pr-4 tabular-nums">{formatNumber(h.wind)}</td>
              <td className="py-1.5 pr-4 tabular-nums">{formatNumber(h.dust, 0)}</td>
              <td className="py-1.5 text-neutral-600 dark:text-neutral-400">
                {h.reasons.map(describeReason).join("; ")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ForecastView({ forecast }: { forecast: Forecast }) {
  const g = forecast.grid_point;
  if (forecast.hours.length === 0) {
    return <p className="text-neutral-600">No forecast is stored for this location yet.</p>;
  }
  return (
    <div className="space-y-6">
      <StaleBanner forecast={forecast} />
      <p className="text-sm text-neutral-500">
        Nearest forecast point {g.lat.toFixed(2)}° N, {g.lon.toFixed(2)}° E ({g.distance_km.toFixed(1)} km away)
        {forecast.issued_at && <> · issued {formatDayHour(forecast.issued_at)}</>}
      </p>
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {forecast.days.map((d) => (
          <DayCard key={d.date} day={d} />
        ))}
      </section>
      <section>
        <h2 className="mb-2 font-semibold">Hour by hour</h2>
        <HourlyChart hours={forecast.hours} />
      </section>
      <details>
        <summary className="cursor-pointer font-semibold">Table of every hour</summary>
        <div className="mt-3">
          <HourTable hours={forecast.hours} />
        </div>
      </details>
    </div>
  );
}
