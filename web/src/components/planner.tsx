"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, api, type Forecast } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ForecastView } from "./forecast";

export const PLACES = [
  { name: "Doha (Corniche)", lat: 25.2854, lon: 51.531 },
  { name: "Lusail", lat: 25.42, lon: 51.49 },
  { name: "Al Wakrah", lat: 25.1715, lon: 51.6034 },
  { name: "Mesaieed", lat: 24.99, lon: 51.55 },
  { name: "Al Khor", lat: 25.684, lon: 51.505 },
  { name: "Ras Laffan", lat: 25.91, lon: 51.55 },
  { name: "Dukhan", lat: 25.43, lon: 50.79 },
];

function parseCoord(v: string | null): number | null {
  if (v === null || v.trim() === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

type Load =
  | { state: "idle" }
  | { state: "loading"; key: string }
  | { state: "done"; key: string; forecast: Forecast }
  | { state: "error"; key: string; message: string };

export function Planner() {
  const params = useSearchParams();
  const router = useRouter();
  const lat = parseCoord(params.get("lat"));
  const lon = parseCoord(params.get("lon"));
  const siteName = params.get("site");
  const key = lat !== null && lon !== null ? `${lat},${lon}` : null;
  const [load, setLoad] = useState<Load>({ state: "idle" });

  useEffect(() => {
    if (lat === null || lon === null || key === null) return;
    const ctl = new AbortController();
    // Mark loading from inside the async task so the effect body itself stays pure.
    queueMicrotask(() => !ctl.signal.aborted && setLoad({ state: "loading", key }));
    api
      .forecast(lat, lon, ctl.signal)
      .then((forecast) => setLoad({ state: "done", key, forecast }))
      .catch((err) => {
        if ((err as Error).name === "AbortError") return;
        setLoad({ state: "error", key, message: (err as Error).message });
      });
    return () => ctl.abort();
  }, [lat, lon, key]);

  const go = (la: number, lo: number) => router.push(`/plan?lat=${la.toFixed(4)}&lon=${lo.toFixed(4)}`);
  const current = load.state !== "idle" && load.key === key ? load : null;

  return (
    <div className="space-y-6">
      <LocationPicker lat={lat} lon={lon} onPick={go} />
      {key === null && (
        <p className="text-neutral-600">
          Pick a place above, enter coordinates, or click a point on the{" "}
          <Link href="/" className="underline">
            map
          </Link>
          .
        </p>
      )}
      {current?.state === "loading" && <p className="text-neutral-500">Loading forecast…</p>}
      {current?.state === "error" && (
        <p role="alert" className="text-red-700">
          {current.message}
        </p>
      )}
      {current?.state === "done" && lat !== null && lon !== null && (
        <>
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 className="text-xl font-semibold">
              {siteName ?? `${lat.toFixed(3)}° N, ${lon.toFixed(3)}° E`}
            </h2>
            {!siteName && <SaveSite lat={lat} lon={lon} />}
          </div>
          <ForecastView forecast={current.forecast} />
        </>
      )}
    </div>
  );
}

function LocationPicker({
  lat,
  lon,
  onPick,
}: {
  lat: number | null;
  lon: number | null;
  onPick: (lat: number, lon: number) => void;
}) {
  const [geoError, setGeoError] = useState<string | null>(null);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {PLACES.map((p) => (
          <button
            key={p.name}
            type="button"
            onClick={() => onPick(p.lat, p.lon)}
            className="rounded-full border border-neutral-300 px-3 py-1 text-sm hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-800"
          >
            {p.name}
          </button>
        ))}
        <button
          type="button"
          className="rounded-full border border-neutral-300 px-3 py-1 text-sm hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-800"
          onClick={() => {
            setGeoError(null);
            navigator.geolocation?.getCurrentPosition(
              (pos) => onPick(pos.coords.latitude, pos.coords.longitude),
              () => setGeoError("Couldn't get your location."),
            );
          }}
        >
          Use my location
        </button>
      </div>
      {geoError && <p className="text-sm text-red-700">{geoError}</p>}
      <form
        key={`${lat},${lon}`}
        className="flex flex-wrap items-end gap-2 text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const la = Number(f.get("lat"));
          const lo = Number(f.get("lon"));
          if (Number.isFinite(la) && Number.isFinite(lo)) onPick(la, lo);
        }}
      >
        <label className="flex flex-col">
          Latitude
          <input name="lat" required inputMode="decimal" defaultValue={lat ?? ""} className="w-32 rounded border px-2 py-1" />
        </label>
        <label className="flex flex-col">
          Longitude
          <input name="lon" required inputMode="decimal" defaultValue={lon ?? ""} className="w-32 rounded border px-2 py-1" />
        </label>
        <button type="submit" className="rounded bg-neutral-900 px-3 py-1.5 font-medium text-white dark:bg-white dark:text-neutral-900">
          Show forecast
        </button>
      </form>
    </div>
  );
}

function SaveSite({ lat, lon }: { lat: number; lon: number }) {
  const { token, user } = useAuth();
  const [name, setName] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  if (!user || !token) {
    return (
      <p className="text-sm text-neutral-500">
        <Link href="/login" className="underline">
          Log in
        </Link>{" "}
        to save this site.
      </p>
    );
  }
  return (
    <form
      className="flex flex-wrap items-center gap-2 text-sm"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setMsg(null);
        try {
          await api.addSite(token, { name, lat, lon });
          setMsg({ ok: true, text: "Saved to My sites." });
          setName("");
        } catch (err) {
          setMsg({ ok: false, text: err instanceof ApiError ? err.message : "Couldn't save." });
        } finally {
          setBusy(false);
        }
      }}
    >
      <label className="sr-only" htmlFor="site-name">
        Site name
      </label>
      <input
        id="site-name"
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="Site name"
        required
        maxLength={80}
        className="rounded border px-2 py-1"
      />
      <button type="submit" disabled={busy} className="rounded border px-3 py-1 font-medium disabled:opacity-50">
        Save site
      </button>
      {msg && (
        <span role="status" className={msg.ok ? "text-green-700" : "text-red-700"}>
          {msg.text}
        </span>
      )}
    </form>
  );
}
