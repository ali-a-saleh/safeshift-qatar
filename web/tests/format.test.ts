import { describe, expect, it } from "vitest";
import { describeReason, formatDay, formatHour, formatWindow, qatarDate } from "@/lib/format";

describe("Qatar time", () => {
  it("shows Qatar time whatever the viewer's time zone", () => {
    expect(Intl.DateTimeFormat().resolvedOptions().timeZone).toBe("America/New_York");
    expect(formatHour("2026-12-10T10:00:00Z")).toBe("13:00");
    expect(qatarDate("2026-12-10T22:30:00Z")).toBe("2026-12-11"); // already the 11th in Doha
  });

  it("formats bare dates without shifting the day", () => {
    expect(formatDay("2026-12-10")).toBe("Thu 10 Dec");
  });
});

describe("formatWindow", () => {
  const day = "2026-07-15";
  it("shows a normal window", () => {
    expect(formatWindow(day, "2026-07-15T05:00:00+03:00", "2026-07-15T10:00:00+03:00")).toBe("05:00–10:00");
  });
  it("shows 24:00 when the window runs to midnight", () => {
    expect(formatWindow(day, "2026-07-15T16:00:00+03:00", "2026-07-16T00:00:00+03:00")).toBe("16:00–24:00");
  });
  it("says all day for a full day", () => {
    expect(formatWindow(day, "2026-07-15T00:00:00+03:00", "2026-07-16T00:00:00+03:00")).toBe("all day");
  });
});

it("explains reason codes in words", () => {
  expect(describeReason("summer_midday_ban")).toMatch(/midday ban/);
  expect(describeReason("something_new")).toBe("something new");
});
