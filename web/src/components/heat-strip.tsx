"use client";

// The 72-hour heat strip along the bottom of the map: a chart and the time control at once.
// Each column is one hour. Its height and colour show the hottest WBGT anywhere in Qatar;
// the band under it shows the worst work status; hatching marks the summer midday ban.
// Drag or click to move through time; it is a keyboard slider too.

import { useRef } from "react";
import { STATUS, formatDay, formatHour, qatarDate } from "@/lib/format";
import { heatCss } from "@/lib/heat";
import { STATUS_CODE } from "@/lib/verdict";

export type StripHour = { time: string; maxWbgt: number | null; worst: number; ban: boolean };

const LO = 14;
const HI = 38;

export function HeatStrip({
  hours,
  index,
  onChange,
  playing,
  onTogglePlay,
}: {
  hours: StripHour[];
  index: number;
  onChange: (i: number) => void;
  playing: boolean;
  onTogglePlay: () => void;
}) {
  const track = useRef<HTMLDivElement>(null);
  const n = hours.length;

  const pick = (clientX: number) => {
    const r = track.current?.getBoundingClientRect();
    if (!r || n === 0) return;
    onChange(Math.min(n - 1, Math.max(0, Math.floor(((clientX - r.left) / r.width) * n))));
  };

  const cur = hours[index];
  return (
    <div className="flex items-stretch gap-3 rounded-lg bg-white/95 p-3 shadow-[0_6px_24px_rgb(13_53_64/0.18)] backdrop-blur">
      <button
        type="button"
        onClick={onTogglePlay}
        aria-label={playing ? "Pause" : "Play the forecast"}
        className="grid w-11 shrink-0 place-items-center rounded-md bg-ink text-white hover:bg-ink/90"
      >
        {playing ? (
          <svg viewBox="0 0 20 20" className="h-5 w-5" aria-hidden>
            <rect x="4" y="3" width="4" height="14" rx="1" fill="currentColor" />
            <rect x="12" y="3" width="4" height="14" rx="1" fill="currentColor" />
          </svg>
        ) : (
          <svg viewBox="0 0 20 20" className="h-5 w-5" aria-hidden>
            <path d="M5 3 L17 10 L5 17 Z" fill="currentColor" />
          </svg>
        )}
      </button>

      <div className="min-w-0 flex-1">
        <div
          ref={track}
          role="slider"
          tabIndex={0}
          aria-label="Forecast hour"
          aria-valuemin={0}
          aria-valuemax={Math.max(n - 1, 0)}
          aria-valuenow={index}
          aria-valuetext={cur ? `${formatDay(cur.time)} ${formatHour(cur.time)}` : undefined}
          className="relative flex h-16 cursor-ew-resize touch-none select-none items-end rounded-sm"
          onPointerDown={(e) => {
            e.currentTarget.setPointerCapture(e.pointerId);
            pick(e.clientX);
          }}
          onPointerMove={(e) => e.buttons === 1 && pick(e.clientX)}
          onKeyDown={(e) => {
            const step = { ArrowRight: 1, ArrowLeft: -1, PageUp: 6, PageDown: -6 }[e.key];
            if (step) onChange(Math.min(n - 1, Math.max(0, index + step)));
            else if (e.key === "Home") onChange(0);
            else if (e.key === "End") onChange(n - 1);
            else if (e.key === " ") onTogglePlay();
            else return;
            e.preventDefault();
          }}
        >
          {hours.map((h, i) => {
            const hr = Number(formatHour(h.time).slice(0, 2));
            const night = hr < 5 || hr >= 19;
            const frac = h.maxWbgt === null ? 0.04 : Math.max(0.06, (h.maxWbgt - LO) / (HI - LO));
            const dayStart = i > 0 && qatarDate(h.time) !== qatarDate(hours[i - 1].time);
            return (
              <div
                key={h.time}
                className={`relative flex h-full flex-1 flex-col justify-end ${night ? "bg-ink/[0.06]" : ""} ${dayStart ? "border-l border-ink/40" : ""}`}
              >
                {dayStart && (
                  <span className="pointer-events-none absolute -top-0.5 left-1 font-condensed text-xs font-semibold whitespace-nowrap text-ink">
                    {formatDay(h.time)}
                  </span>
                )}
                <div className="relative mx-[0.5px]" style={{ height: `${frac * 78}%`, background: heatCss(h.maxWbgt) }}>
                  {h.ban && <div className="ban-hatch absolute inset-0" />}
                </div>
                <div className="mx-[0.5px] mt-[2px] h-1.5" style={{ background: STATUS[STATUS_CODE[h.worst]].colour }} />
              </div>
            );
          })}
          {n > 0 && (
            <div
              aria-hidden
              className="pointer-events-none absolute inset-y-[-4px] rounded-sm border-2 border-ink"
              style={{ left: `${(index / n) * 100}%`, width: `${100 / n}%`, minWidth: 6 }}
            />
          )}
        </div>
        <div className="mt-1 flex justify-between text-xs text-ink-soft">
          <span>Hottest point in Qatar, hour by hour</span>
          <span className="hidden sm:inline">Drag, or use the arrow keys</span>
        </div>
      </div>
    </div>
  );
}
