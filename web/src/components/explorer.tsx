"use client";

// Home page: the whole country's heat stress through the forecast.
// Loaded only in the browser (map-loader.tsx) because MapLibre needs WebGL.

import "maplibre-gl/dist/maplibre-gl.css";

import Link from "next/link";
import { Map as MapLibre, NavigationControl, setWorkerUrl, type CanvasSource, type GeoJSONSource } from "maplibre-gl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, type Status } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { STATUS, WBGT_CAUTION, WBGT_LIMIT, formatDay, formatHour } from "@/lib/format";
import {
  FIELD_BOUNDS,
  buildGeometry,
  fieldValues,
  paintField,
  rampGradient,
  sampleField,
  type FieldGeometry,
  type LandShape,
} from "@/lib/heat";
import { PLACES, nearestIndex } from "@/lib/places";
import { STATUS_CODE, countryVerdict } from "@/lib/verdict";
import { HeatStrip, type StripHour } from "./heat-strip";

setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");

type Series = components["schemas"]["MapSeriesOut"];

// Free vector basemap, no key: https://openfreemap.org (map data © OpenStreetMap contributors).
const BASEMAP = process.env.NEXT_PUBLIC_BASEMAP_STYLE ?? "https://tiles.openfreemap.org/styles/positron";
const { west, south, east, north } = FIELD_BOUNDS;
const CORNERS: [[number, number], [number, number], [number, number], [number, number]] = [
  [west, north],
  [east, north],
  [east, south],
  [west, south],
];
const STEP_MS = 650;

type Hover = { x: number; y: number; lon: number; lat: number; wbgt: number | null };

export default function Explorer() {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibre | null>(null);
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [series, setSeries] = useState<Series | null>(null);
  const [land, setLand] = useState<LandShape | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [hover, setHover] = useState<Hover | null>(null);
  const [picked, setPicked] = useState<{ lon: number; lat: number } | null>(null);
  const [more, setMore] = useState(false); // phones: places and legend folded away

  // Data: every forecast hour at every grid point, and the coastline.
  useEffect(() => {
    const ctl = new AbortController();
    Promise.all([
      // Served by this site's cache (app/data/series), so it's instant even when the API sleeps.
      fetch("/data/series", { signal: ctl.signal }).then(async (r) => {
        const body = await r.json();
        if (!r.ok) throw new ApiError(r.status, body.detail ?? "Couldn't load the forecast.");
        return body as Series;
      }),
      fetch("/qatar.geojson", { signal: ctl.signal }).then((r) => r.json()),
    ])
      .then(([s, geo]) => {
        if (s.times.length === 0) setError("The forecast hasn't loaded yet. It refreshes every 6 hours.");
        setSeries(s);
        setLand(geo.features[0].geometry.coordinates as LandShape);
      })
      .catch((err) => {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : "Couldn't load the forecast.");
      });
    return () => ctl.abort();
  }, []);

  const geometry = useMemo<FieldGeometry | null>(
    () => (series && land && series.points.length ? buildGeometry(series.points, land) : null),
    [series, land],
  );
  const field = useMemo(
    () => (geometry && series?.wbgt[index] ? fieldValues(geometry, series.wbgt[index]) : null),
    [geometry, series, index],
  );

  // The map.
  useEffect(() => {
    if (!container.current) return;
    canvas.current = document.createElement("canvas");
    const m = new MapLibre({
      container: container.current,
      style: BASEMAP,
      center: [51.2, 25.3],
      zoom: 7,
      // Loose limits: the framing below shifts the view west to clear the side panel.
      maxBounds: [
        [47.0, 22.0],
        [55.0, 28.5],
      ],
      attributionControl: { compact: true },
    });
    m.addControl(new NavigationControl({ showCompass: false }), "top-right");
    m.on("load", () => {
      // Frame the country clear of the side panel and the heat strip.
      m.fitBounds(
        [
          [50.75, 24.47],
          [51.64, 26.17],
        ],
        {
          duration: 0,
          padding:
            window.innerWidth >= 768
              ? { top: 32, bottom: 150, left: 450, right: 64 }
              : { top: 16, bottom: 210, left: 16, right: 16 },
        },
      );
      m.addSource("land", { type: "geojson", data: "/qatar.geojson" });
      m.addSource("heat", { type: "canvas", canvas: canvas.current!, coordinates: CORNERS, animate: false });
      // Put the heat under the basemap's labels so place names stay readable.
      const firstSymbol = m.getStyle().layers.find((l) => l.type === "symbol")?.id;
      m.addLayer({ id: "heat", type: "raster", source: "heat", paint: { "raster-resampling": "linear", "raster-fade-duration": 0 } }, firstSymbol);
      m.addLayer({ id: "coast", type: "line", source: "land", paint: { "line-color": "#0D3540", "line-width": 1.2, "line-opacity": 0.55 } }, firstSymbol);
      m.addSource("picked", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({
        id: "picked",
        type: "circle",
        source: "picked",
        paint: { "circle-radius": 7, "circle-color": "#ffffff", "circle-stroke-color": "#0D3540", "circle-stroke-width": 3 },
      });
      setMapReady(true);
    });
    map.current = m;
    return () => {
      m.remove();
      map.current = null;
    };
  }, []);

  // Draw the field for the chosen hour into the canvas, then push one frame to the map.
  useEffect(() => {
    const m = map.current;
    const c = canvas.current;
    if (!mapReady || !m || !c || !geometry || !field) return;
    if (c.width !== geometry.width) {
      c.width = geometry.width;
      c.height = geometry.height;
    }
    const ctx = c.getContext("2d")!;
    const img = ctx.createImageData(geometry.width, geometry.height);
    paintField(geometry, field, img.data);
    ctx.putImageData(img, 0, 0);
    const src = m.getSource("heat") as CanvasSource | undefined;
    src?.play();
    const id = requestAnimationFrame(() => requestAnimationFrame(() => src?.pause()));
    return () => cancelAnimationFrame(id);
  }, [mapReady, geometry, field]);

  // Hover read-out and click to pick a spot.
  const latest = useRef({ geometry, field });
  useEffect(() => {
    latest.current = { geometry, field };
  }, [geometry, field]);
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m) return;
    const onMove = (e: { point: { x: number; y: number }; lngLat: { lng: number; lat: number } }) => {
      const { geometry: g, field: f } = latest.current;
      const v = g && f ? sampleField(g, f, e.lngLat.lng, e.lngLat.lat) : null;
      setHover(v === null ? null : { x: e.point.x, y: e.point.y, lon: e.lngLat.lng, lat: e.lngLat.lat, wbgt: v });
    };
    const onLeave = () => setHover(null);
    const onClick = (e: { lngLat: { lng: number; lat: number } }) => setPicked({ lon: e.lngLat.lng, lat: e.lngLat.lat });
    m.on("mousemove", onMove);
    m.on("mouseout", onLeave);
    m.on("click", onClick);
    return () => {
      m.off("mousemove", onMove);
      m.off("mouseout", onLeave);
      m.off("click", onClick);
    };
  }, [mapReady]);

  useEffect(() => {
    const src = map.current?.getSource("picked") as GeoJSONSource | undefined;
    src?.setData({
      type: "FeatureCollection",
      features: picked ? [{ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [picked.lon, picked.lat] } }] : [],
    });
  }, [picked, mapReady]);

  // Playback.
  const n = series?.times.length ?? 0;
  useEffect(() => {
    if (!playing || n === 0) return;
    const id = setInterval(() => setIndex((i) => (i + 1) % n), STEP_MS);
    return () => clearInterval(id);
  }, [playing, n]);
  const choose = useCallback((i: number) => {
    setPlaying(false);
    setIndex(i);
  }, []);

  const strip = useMemo<StripHour[]>(
    () =>
      series
        ? series.times.map((t, h) => {
            const vals = series.wbgt[h].filter((v): v is number => v !== null);
            return {
              time: t,
              maxWbgt: vals.length ? Math.max(...vals) : null,
              worst: Math.max(0, ...series.status[h]),
              ban: series.ban[h],
            };
          })
        : [],
    [series],
  );

  const time = series?.times[index];
  const verdict = series && time ? countryVerdict(series.status[index], series.ban[index]) : null;
  const places = useMemo(
    () =>
      series?.points.length
        ? PLACES.map((p) => {
            const i = nearestIndex(series.points, p.lat, p.lon);
            return { ...p, wbgt: series.wbgt[index]?.[i] ?? null, status: STATUS_CODE[series.status[index]?.[i] ?? 1] };
          })
        : [],
    [series, index],
  );
  const pickedReading = picked && geometry && field ? sampleField(geometry, field, picked.lon, picked.lat) : null;
  const pickedStatus: Status | null =
    pickedReading === null ? null : series?.ban[index] || pickedReading > WBGT_LIMIT ? "stop" : pickedReading > WBGT_CAUTION ? "caution" : "safe";

  return (
    <div className="relative flex-1 overflow-hidden">
      <div className="absolute inset-0">
        <div ref={container} className="h-full w-full" data-testid="map" />
      </div>

      {hover && (
        <div
          className="pointer-events-none absolute z-10 rounded bg-ink px-2 py-1 text-sm text-white shadow"
          style={{ left: hover.x + 14, top: hover.y + 14 }}
        >
          <span className="font-condensed text-base font-semibold">{hover.wbgt?.toFixed(1)} °C</span> WBGT
        </div>
      )}

      <aside className="absolute top-4 left-4 z-10 w-[min(25rem,calc(100%-2rem))] max-h-[calc(100%-15rem)] md:max-h-[calc(100%-11rem)] overflow-y-auto rounded-lg bg-white/95 shadow-[0_6px_24px_rgb(13_53_64/0.18)] backdrop-blur">
        <div className="p-5">
          {error && (
            <p role="alert" className="text-stop">
              {error}
            </p>
          )}
          {!error && !verdict && <p className="text-ink-soft">Loading the forecast…</p>}
          {verdict && time && (
            <>
              <p className="text-ink-soft">
                {formatDay(time)}, {formatHour(time)} <span className="text-ink-soft/70">Qatar time</span>
              </p>
              <h1
                className="mt-1 font-condensed text-[1.75rem] leading-[1.02] md:text-[2.15rem] font-bold tracking-tight"
                style={{ color: verdict.level === "safe" ? "#0D3540" : STATUS[verdict.level].ink }}
                aria-live="polite"
              >
                {verdict.headline}
              </h1>
            </>
          )}

          {pickedReading !== null && picked && pickedStatus && (
            <div className="mt-4 rounded-md border border-rule p-3">
              <div className="flex items-baseline justify-between gap-2">
                <p className="font-medium">
                  {picked.lat.toFixed(3)}° N, {picked.lon.toFixed(3)}° E
                </p>
                <button type="button" onClick={() => setPicked(null)} className="text-sm text-ink-soft underline">
                  Clear
                </button>
              </div>
              <p className="mt-1">
                <span className="font-condensed text-2xl font-semibold">{pickedReading.toFixed(1)} °C</span>{" "}
                <span className="font-semibold" style={{ color: STATUS[pickedStatus].ink }}>
                  {STATUS[pickedStatus].label}
                </span>
              </p>
              <Link
                href={`/plan?lat=${picked.lat.toFixed(4)}&lon=${picked.lon.toFixed(4)}`}
                className="mt-2 inline-block rounded-md bg-ink px-3 py-1.5 font-medium text-white hover:bg-ink/90"
              >
                Plan work at this spot
              </Link>
            </div>
          )}
          {pickedReading === null && verdict && (
            <p className="mt-3 text-ink-soft">Click or tap anywhere on land to plan work there.</p>
          )}
          <button
            type="button"
            onClick={() => setMore((m) => !m)}
            aria-expanded={more}
            className="mt-3 text-sm font-medium underline md:hidden"
          >
            {more ? "Hide places and legend" : "Show places and legend"}
          </button>
        </div>
        <div className={more ? "" : "hidden md:block"}>

        {places.length > 0 && (
          <table className="w-full border-t border-rule text-[15px]">
            <caption className="sr-only">Heat stress at main work areas this hour</caption>
            <tbody>
              {places.map((p) => (
                <tr key={p.name} className="border-b border-rule/60 last:border-0">
                  <th scope="row" className="py-1.5 pl-5 text-left font-medium">
                    <Link href={`/plan?lat=${p.lat}&lon=${p.lon}&site=${encodeURIComponent(p.name)}`} className="hover:underline">
                      {p.name}
                    </Link>
                  </th>
                  <td className="py-1.5 text-right font-condensed text-lg font-semibold tabular-nums">
                    {p.wbgt === null ? "–" : `${p.wbgt.toFixed(1)}°`}
                  </td>
                  <td className="w-28 py-1.5 pr-5 pl-3">
                    <span className="flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: STATUS[p.status].colour }} aria-hidden />
                      {STATUS[p.status].label}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <div className="border-t border-rule px-5 py-4">
          <div className="relative h-3 rounded-sm" style={{ background: rampGradient(16, 36) }} aria-hidden />
          <div className="relative mt-1 h-4 text-xs text-ink-soft">
            {[20, 25, WBGT_CAUTION, WBGT_LIMIT].map((v) => (
              <span key={v} className="absolute -translate-x-1/2" style={{ left: `${((v - 16) / 20) * 100}%` }}>
                {v}
              </span>
            ))}
          </div>
          <p className="mt-1 text-sm text-ink-soft">
            WBGT in °C. Work stops above {WBGT_LIMIT} °C; the dark line on the map traces that edge.
          </p>
        </div>
        </div>
      </aside>

      {strip.length > 0 && (
        <div className="absolute inset-x-4 bottom-16 z-10 md:bottom-4">
          <HeatStrip
            hours={strip}
            index={index}
            onChange={choose}
            playing={playing}
            onTogglePlay={() => setPlaying((p) => !p)}
          />
        </div>
      )}
    </div>
  );
}
