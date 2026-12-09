"use client";

import dynamic from "next/dynamic";

// MapLibre touches window when imported, so it is loaded only in the browser.
export const MapLoader = dynamic(() => import("./explorer"), {
  ssr: false,
  loading: () => (
    <div className="flex flex-1 items-center justify-center text-sm text-ink-soft">Loading map…</div>
  ),
});
