import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { CalendarAlerts, NextWarning, googleCalendarUrl, webcalUrl } from "@/components/calendar-alerts";
import type { Site } from "@/lib/api";
import { forecast, hour, jsonResponse } from "./fixtures";

const site = (id: number, name: string, token = "a".repeat(64)): Site => ({
  id, name, lat: 25.4, lon: 51.5, created_at: "2026-12-09T00:00:00Z", calendar_token: token,
});

describe("calendar links", () => {
  it("subscribes with webcal and via Google Calendar", () => {
    expect(webcalUrl("a".repeat(64))).toMatch(/^webcal:\/\/.+\/calendar\/a{64}\.ics$/);
    expect(googleCalendarUrl("abc")).toContain("calendar.google.com/calendar/r?cid=webcal%3A%2F%2F");
  });
});

describe("CalendarAlerts", () => {
  it("resets the link after confirming and passes the new site up", async () => {
    const updated = site(7, "Lusail tower", "b".repeat(64));
    const fetchMock = vi.fn(async () => jsonResponse(updated));
    vi.stubGlobal("fetch", fetchMock);
    const onReset = vi.fn();
    render(<CalendarAlerts site={site(7, "Lusail tower")} token="tok" onReset={onReset} />);
    await userEvent.click(screen.getByRole("button", { name: "Get alerts in your calendar" }));
    expect(screen.getByRole("link", { name: "Subscribe on this device" })).toHaveAttribute("href", expect.stringMatching(/^webcal:/));
    await userEvent.click(screen.getByRole("button", { name: "Reset link" }));
    expect(fetchMock).not.toHaveBeenCalled(); // asks first
    await userEvent.click(screen.getByRole("button", { name: "Reset now" }));
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/sites\/7\/calendar\/reset$/);
    expect(init.method).toBe("POST");
    expect(onReset).toHaveBeenCalledWith(updated);
  });
});

describe("NextWarning", () => {
  it("names the soonest caution or stop across all sites", () => {
    const quiet = forecast({ hours: [hour("2026-12-10T10:00:00+03:00", "safe", 25)] });
    const busy = forecast({
      hours: [
        hour("2026-12-10T12:00:00+03:00", "stop", 33),
        hour("2026-12-10T13:00:00+03:00", "stop", 33.5),
        hour("2026-12-10T14:00:00+03:00", "safe", 29),
      ],
    });
    const early = forecast({ hours: [hour("2026-12-10T11:00:00+03:00", "caution", 31)] });
    render(
      <NextWarning
        sites={[site(1, "Dukhan"), site(2, "Mesaieed"), site(3, "Al Khor")]}
        forecasts={{ 1: quiet, 2: busy, 3: early }}
      />,
    );
    expect(screen.getByText(/Next warning: take care/)).toBeInTheDocument();
    expect(screen.getByText(/at Al Khor, Thu 10 Dec, 11:00–12:00/)).toBeInTheDocument();
  });

  it("says when there are no warnings at all", () => {
    const quiet = forecast({ hours: [hour("2026-12-10T10:00:00+03:00", "safe", 25)] });
    render(<NextWarning sites={[site(1, "Dukhan")]} forecasts={{ 1: quiet }} />);
    expect(screen.getByText(/No caution or stop hours/)).toBeInTheDocument();
  });
});
