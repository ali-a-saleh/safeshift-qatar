"use client";

// Map of Qatar with every forecast grid point coloured safe / caution / stop for the chosen
// hour. Loaded with next/dynamic and ssr: false, because MapLibre needs WebGL and window.

import "maplibre-gl/dist/maplibre-gl.css";

import Link from "next/link";
import { Map as MapLibre, Marker, NavigationControl, setWorkerUrl, type GeoJSONSource } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { ApiError, api, type MapFeature, type MapLayer, type MapTimes } from "@/lib/api";
import { STATUS, describeReason, formatDayHour, formatNumber } from "@/lib/format";
import { Legend } from "./status";

setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");

// Free vector basemap, no API key: https://openfreemap.org (data © OpenStreetMap).
const BASEMAP = process.env.NEXT_PUBLIC_BASEMAP_STYLE ?? "https://tiles.openfreemap.org/styles/positron";
const QATAR_BOUNDS: [[number, number], [number, number]] = [
  [50.7, 24.45],
  [51.7, 26.2],
];

type Selected =
  | { kind: "point"; feature: MapFeature }
  | { kind: "spot"; lat: number; lon: number }
  | null;

export const statusColourExpression = [
  "match",
  ["get", "status"],
  "stop",
  STATUS.stop.colour,
  "caution",
  STATUS.caution.colour,
  STATUS.safe.colour,
] as const;

export default function MapView() {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibre | null>(null);
  const [styleReady, setStyleReady] = useState(false);
  const [times, setTimes] = useState<MapTimes | null>(null);
  const [index, setIndex] = useState(0);
  const [layer, setLayer] = useState<MapLayer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Selected>(null);
  const cache = useRef(new globalThis.Map<string, MapLayer>());

  // Create the map once.
  useEffect(() => {
    if (!container.current) return;
    const m = new MapLibre({
      container: container.current,
      style: BASEMAP,
      bounds: QATAR_BOUNDS,
      fitBoundsOptions: { padding: 24 },
      maxBounds: [
        [49.5, 23.5],
        [53, 27.2],
      ],
    });
    m.addControl(new NavigationControl({ showCompass: false }), "top-right");
    m.on("load", () => {
      m.addSource("wbgt", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({
        id: "wbgt",
        type: "circle",
        source: "wbgt",
        paint: {
          "circle-color": statusColourExpression as unknown as string,
          "circle-opacity": 0.75,
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1,
          // Grid points are 0.1° (about 11 km) apart; grow circles with zoom so they tile.
          "circle-radius": ["interpolate", ["exponential", 2], ["zoom"], 7, 9, 9, 36, 11, 144],
        },
      });
      m.on("click", (e) => {
        const hit = m.queryRenderedFeatures(e.point, { layers: ["wbgt"] })[0];
        if (hit) {
          const props = { ...hit.properties } as MapFeature["properties"];
          // MapLibre returns nested properties as JSON strings.
          if (typeof props.reasons === "string") props.reasons = JSON.parse(props.reasons);
          const coords = (hit.geometry as GeoJSON.Point).coordinates as [number, number];
          setSelected({ kind: "point", feature: { type: "Feature", geometry: { type: "Point", coordinates: coords }, properties: props } });
        } else {
          setSelected({ kind: "spot", lat: e.lngLat.lat, lon: e.lngLat.lng });
        }
      });
      m.on("mouseenter", "wbgt", () => (m.getCanvas().style.cursor = "pointer"));
      m.on("mouseleave", "wbgt", () => (m.getCanvas().style.cursor = ""));
      setStyleReady(true);
    });
    map.current = m;
    return () => {
      m.remove();
      map.current = null;
    };
  }, []);

  // Load the list of forecast hours.
  useEffect(() => {
    const ctl = new AbortController();
    api
      .mapTimes(ctl.signal)
      .then((t) => {
        setTimes(t);
        if (t.times.length === 0) setError("No forecast is loaded yet.");
      })
      .catch((err) => err.name !== "AbortError" && setError((err as Error).message));
    return () => ctl.abort();
  }, []);

  const time = times?.times[index];

  // Load the layer for the chosen hour (cached, so moving the slider back is instant).
  useEffect(() => {
    if (!time) return;
    const hit = cache.current.get(time);
    if (hit) {
      setLayer(hit);
      return;
    }
    const ctl = new AbortController();
    api
      .mapLayer(time, ctl.signal)
      .then((fc) => {
        cache.current.set(time, fc);
        setLayer(fc);
      })
      .catch((err) => {
        if (err.name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : "Couldn't load the map layer.");
      });
    return () => ctl.abort();
  }, [time]);

  // Push the layer into the map.
  useEffect(() => {
    if (!styleReady || !layer) return;
    (map.current?.getSource("wbgt") as GeoJSONSource | undefined)?.setData(layer as GeoJSON.FeatureCollection);
  }, [styleReady, layer]);

  // Mark the selected spot; its details are in the side panel.
  useEffect(() => {
    const m = map.current;
    if (!m || !selected) return;
    const [lon, lat] = selected.kind === "point" ? selected.feature.geometry.coordinates : [selected.lon, selected.lat];
    const marker = new Marker({ color: "#171717" }).setLngLat([lon, lat]).addTo(m);
    return () => {
      marker.remove();
    };
  }, [selected]);

  const counts = layer?.features.reduce(
    (acc, f) => ({ ...acc, [f.properties.status]: acc[f.properties.status] + 1 }),
    { safe: 0, caution: 0, stop: 0 },
  );

  return (
    <div className="relative flex-1">
      {/* MapLibre sets position: relative on its container, so the container fills a
          positioned wrapper instead of being positioned itself. */}
      <div className="absolute inset-0">
        <div ref={container} className="h-full w-full" data-testid="map" />
      </div>

      <aside className="absolute top-3 left-3 w-[min(22rem,calc(100%-1.5rem))] space-y-3 rounded-lg bg-white/95 p-4 text-neutral-900 shadow-lg backdrop-blur">
        <div>
          <h1 className="text-lg font-semibold">Heat stress across Qatar</h1>
          <p className="text-sm text-neutral-600">
            Forecast WBGT and work status at each grid point. Click a point to plan.
          </p>
        </div>

        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}

        {times && times.times.length > 0 && time && (
          <div>
            <label htmlFor="hour" className="text-sm font-medium">
              {formatDayHour(time)} <span className="font-normal text-neutral-500">Qatar time</span>
            </label>
            <div className="mt-1 flex items-center gap-2">
              <button
                type="button"
                aria-label="Previous hour"
                className="rounded border px-2 disabled:opacity-40"
                disabled={index === 0}
                onClick={() => setIndex((i) => i - 1)}
              >
                ‹
              </button>
              <input
                id="hour"
                type="range"
                min={0}
                max={times.times.length - 1}
                value={index}
                onChange={(e) => setIndex(Number(e.target.value))}
                className="flex-1 accent-neutral-800"
              />
              <button
                type="button"
                aria-label="Next hour"
                className="rounded border px-2 disabled:opacity-40"
                disabled={index === times.times.length - 1}
                onClick={() => setIndex((i) => i + 1)}
              >
                ›
              </button>
            </div>
            {counts && (
              <p className="mt-1 text-xs text-neutral-500">
                {counts.safe} safe · {counts.caution} caution · {counts.stop} stop points
              </p>
            )}
          </div>
        )}

        <Legend compact />

        {selected && <SelectionPanel selected={selected} onClose={() => setSelected(null)} />}
      </aside>
    </div>
  );
}

function SelectionPanel({ selected, onClose }: { selected: NonNullable<Selected>; onClose: () => void }) {
  const [lon, lat] = selected.kind === "point" ? selected.feature.geometry.coordinates : [selected.lon, selected.lat];
  const href = `/plan?lat=${lat.toFixed(4)}&lon=${lon.toFixed(4)}`;
  return (
    <div className="border-t pt-3 text-sm">
      <div className="flex items-start justify-between">
        <p className="font-medium">
          {lat.toFixed(3)}° N, {lon.toFixed(3)}° E
        </p>
        <button type="button" onClick={onClose} aria-label="Close" className="text-neutral-500">
          ✕
        </button>
      </div>
      {selected.kind === "point" ? (
        <>
          <p className="mt-1">
            <span className="font-semibold" style={{ color: STATUS[selected.feature.properties.status].colour }}>
              {STATUS[selected.feature.properties.status].label}
            </span>{" "}
            · WBGT {formatNumber(selected.feature.properties.wbgt)} °C · air{" "}
            {formatNumber(selected.feature.properties.temperature)} °C · humidity{" "}
            {formatNumber(selected.feature.properties.humidity, 0)}%
          </p>
          {selected.feature.properties.reasons.length > 0 && (
            <p className="text-neutral-600">{selected.feature.properties.reasons.map(describeReason).join("; ")}</p>
          )}
        </>
      ) : (
        <p className="mt-1 text-neutral-600">No grid point here. Plan with the nearest one.</p>
      )}
      <Link href={href} className="mt-2 inline-block rounded bg-neutral-900 px-3 py-1.5 font-medium text-white">
        Plan work here →
      </Link>
    </div>
  );
}
