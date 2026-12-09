import { describe, expect, it } from "vitest";
import { countryVerdict, describeDay, runs } from "@/lib/verdict";
import { hour } from "./fixtures";

const day = "2026-07-15";
const at = (h: number) => `2026-07-15T${String(h).padStart(2, "0")}:00:00+03:00`;

describe("describeDay", () => {
  it("groups hours into work, take care and stop spans", () => {
    const hours = [
      ...[5, 6, 7, 8, 9].map((h) => hour(at(h), "safe", 28)),
      hour(at(10), "stop", 30, ["summer_midday_ban"]),
      hour(at(11), "stop", 33, ["summer_midday_ban", "wbgt_over_limit"]),
      hour(at(16), "caution", 31, ["wbgt_near_limit"]),
      hour(at(17), "safe", 29),
    ];
    expect(describeDay(day, hours)).toBe("Work 05:00–10:00 and 17:00–18:00. Take care 16:00–17:00. Stop 10:00–12:00.");
  });

  it("does not join hours across a gap in the data", () => {
    expect(runs([hour(at(1), "safe", 20), hour(at(3), "safe", 20)])).toHaveLength(2);
  });

  it("ends a run at midnight with 24:00", () => {
    const hours = [22, 23].map((h) => hour(at(h), "safe", 25));
    expect(describeDay(day, hours)).toBe("Work 22:00–24:00.");
  });

  it("says all day for a full safe day", () => {
    const hours = Array.from({ length: 24 }, (_, h) => hour(at(h), "safe", 20));
    expect(describeDay(day, hours)).toBe("Safe to work all day.");
  });
});

describe("countryVerdict", () => {
  it("puts the midday ban first", () => {
    expect(countryVerdict([0, 0], true).headline).toMatch(/Midday ban/);
  });
  it("gives the share of Qatar at stop", () => {
    expect(countryVerdict([2, 0, 0, 1], false)).toEqual({ headline: "Stop work across 25% of Qatar", level: "stop" });
  });
  it("reports caution when nothing is at stop", () => {
    expect(countryVerdict([1, 0], false).level).toBe("caution");
  });
  it("says safe when every point is safe", () => {
    expect(countryVerdict([0, 0], false).headline).toBe("Safe to work across Qatar");
  });
});
