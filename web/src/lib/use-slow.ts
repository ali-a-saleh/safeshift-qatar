"use client";

import { useEffect, useState } from "react";

/**
 * True once `busy` has lasted longer than `ms`. The API runs on a free plan that sleeps when
 * idle, so the first request can take about a minute; this lets the page say so.
 */
export function useSlow(busy: boolean, ms = 4000): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!busy) return;
    const id = setTimeout(() => setSlow(true), ms);
    return () => {
      clearTimeout(id);
      setSlow(false);
    };
  }, [busy, ms]);
  return busy && slow;
}

export const WAKING =
  "Waking the SafeShift server. It sleeps when nobody has used it for a while, so this first request can take up to a minute.";
