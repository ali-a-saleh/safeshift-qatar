// Hand-written test inputs in the shape the API returns. Not real weather.
import type { Forecast, Hour } from "@/lib/api";

export function hour(time: string, status: Hour["status"], wbgt: number | null, reasons: string[] = []): Hour {
  return { time, status, reasons, wbgt, temperature: 30, humidity: 40, wind: 3, solar: 500, dust: 80 };
}

export function forecast(overrides: Partial<Forecast> = {}): Forecast {
  return {
    grid_point: { id: 69, lat: 25.3, lon: 51.5, distance_km: 3.5 },
    issued_at: "2026-12-10T05:00:00+03:00",
    stale: false,
    days: [
      {
        date: "2026-12-10",
        safe_hours: 2,
        caution_hours: 1,
        stop_hours: 1,
        peak_wbgt: 33.2,
        peak_time: "2026-12-10T13:00:00+03:00",
        longest_safe_window: { start: "2026-12-10T10:00:00+03:00", end: "2026-12-10T12:00:00+03:00" },
      },
    ],
    hours: [
      hour("2026-12-10T10:00:00+03:00", "safe", 26.0),
      hour("2026-12-10T11:00:00+03:00", "safe", 29.0),
      hour("2026-12-10T12:00:00+03:00", "caution", 31.0, ["wbgt_near_limit"]),
      hour("2026-12-10T13:00:00+03:00", "stop", 33.2, ["wbgt_over_limit"]),
    ],
    ...overrides,
  };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
