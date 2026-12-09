"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type Site } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export function Sites() {
  const { token, user, ready } = useAuth();
  const [sites, setSites] = useState<Site[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    if (!token) return;
    try {
      setSites(await api.sites(token));
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't load your sites.");
    }
  }, [token]);

  useEffect(() => {
    if (!user || !token) return;
    let live = true;
    api
      .sites(token)
      .then((s) => live && setSites(s))
      .catch((err) => live && setError(err instanceof ApiError ? err.message : "Couldn't load your sites."));
    return () => {
      live = false;
    };
  }, [user, token]);

  if (!ready) return <p className="text-neutral-500">Loading…</p>;
  if (!user) {
    return (
      <p>
        <Link href="/login?next=/sites" className="underline">
          Log in
        </Link>{" "}
        to see your saved sites.
      </p>
    );
  }
  if (error) return <p role="alert" className="text-red-700">{error}</p>;
  if (!sites) return <p className="text-neutral-500">Loading…</p>;
  if (sites.length === 0) {
    return (
      <p className="text-neutral-600">
        No saved sites yet. Open the{" "}
        <Link href="/plan" className="underline">
          planner
        </Link>
        , pick a location and save it.
      </p>
    );
  }
  return (
    <ul className="divide-y divide-neutral-200 rounded-lg border border-neutral-200 dark:divide-neutral-800 dark:border-neutral-800">
      {sites.map((s) => (
        <li key={s.id} className="flex items-center gap-4 p-4">
          <div className="flex-1">
            <p className="font-medium">{s.name}</p>
            <p className="text-sm text-neutral-500">
              {s.lat.toFixed(3)}° N, {s.lon.toFixed(3)}° E
            </p>
          </div>
          <Link
            href={`/plan?lat=${s.lat}&lon=${s.lon}&site=${encodeURIComponent(s.name)}`}
            className="rounded bg-neutral-900 px-3 py-1.5 text-sm font-medium text-white dark:bg-white dark:text-neutral-900"
          >
            Forecast
          </Link>
          <button
            type="button"
            className="text-sm text-red-700 underline"
            onClick={async () => {
              if (!token) return;
              try {
                await api.deleteSite(token, s.id);
              } catch (err) {
                setError(err instanceof ApiError ? err.message : "Couldn't delete.");
                return;
              }
              await reload();
            }}
          >
            Delete<span className="sr-only"> {s.name}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
