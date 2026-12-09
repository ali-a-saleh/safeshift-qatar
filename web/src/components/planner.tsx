"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, api, type Forecast } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PLACES, nearestIndex } from "@/lib/places";
import { WAKING, useSlow } from "@/lib/use-slow";
import { ForecastView } from "./forecast";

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

  const place = (() => {
    if (siteName) return siteName;
    if (lat === null || lon === null) return "";
    const p = PLACES[nearestIndex(PLACES, lat, lon)];
    const km = Math.hypot((p.lat - lat) * 111, (p.lon - lon) * 111 * Math.cos((lat * Math.PI) / 180));
    return km < 4 ? p.name : km < 25 ? `this spot near ${p.name}` : "this spot";
  })();

  const go = (la: number, lo: number) => router.push(`/plan?lat=${la.toFixed(4)}&lon=${lo.toFixed(4)}`);
  const current = load.state !== "idle" && load.key === key ? load : null;
  const slow = useSlow(current?.state === "loading");

  return (
    <div className="space-y-6">
      <LocationPicker lat={lat} lon={lon} onPick={go} />
      {key === null && (
        <p className="text-ink-soft">
          Pick a place above, enter coordinates, or click a point on the{" "}
          <Link href="/" className="underline">
            map
          </Link>
          .
        </p>
      )}
      {current?.state === "loading" && (
        <p className="text-ink-soft" role="status">
          {slow ? WAKING : "Loading the forecast…"}
        </p>
      )}
      {current?.state === "error" && (
        <p role="alert" className="border-l-4 border-stop bg-stop/10 p-3">
          {current.message}
        </p>
      )}
      {current?.state === "done" && lat !== null && lon !== null && (
        <>
          {!siteName && <SaveSite lat={lat} lon={lon} />}
          <ForecastView forecast={current.forecast} place={place} />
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
            className="rounded-md border border-ink/20 bg-white px-3 py-1.5 font-medium hover:border-ink"
          >
            {p.name}
          </button>
        ))}
        <button
          type="button"
          className="rounded-md border border-ink/20 bg-white px-3 py-1.5 font-medium hover:border-ink"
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
      {geoError && <p className="text-stop">{geoError}</p>}
      <form
        key={`${lat},${lon}`}
        className="flex flex-wrap items-end gap-3"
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
          <input name="lat" required inputMode="decimal" defaultValue={lat ?? ""} className="mt-1 w-32 rounded-md border border-ink/25 bg-white px-2 py-1.5" />
        </label>
        <label className="flex flex-col">
          Longitude
          <input name="lon" required inputMode="decimal" defaultValue={lon ?? ""} className="mt-1 w-32 rounded-md border border-ink/25 bg-white px-2 py-1.5" />
        </label>
        <button type="submit" className="rounded-md bg-ink px-4 py-2 font-medium text-white hover:bg-ink/90">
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
      <p className="text-ink-soft">
        <Link href="/login" className="underline">
          Log in
        </Link>{" "}
        to save this location as one of your sites.
      </p>
    );
  }
  return (
    <form
      className="flex flex-wrap items-center gap-2 rounded-lg border border-rule bg-white/70 p-3"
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
        placeholder="Name this site, e.g. Lusail tower"
        required
        maxLength={80}
        className="rounded-md border border-ink/25 bg-white px-2 py-1.5"
      />
      <button type="submit" disabled={busy} className="rounded-md bg-ink px-3 py-1.5 font-medium text-white disabled:opacity-50">
        Save to My sites
      </button>
      {msg && (
        <span role="status" className={msg.ok ? "text-safe" : "text-stop"}>
          {msg.text}
        </span>
      )}
    </form>
  );
}
