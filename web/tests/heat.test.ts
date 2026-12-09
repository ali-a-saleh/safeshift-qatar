import { describe, expect, it } from "vitest";
import { buildGeometry, fieldValues, heatRgb, insideLand, sampleField, type LandShape } from "@/lib/heat";

// A square "country" 0.4° across, with four grid points at its corners.
const land: LandShape = [[[[51, 25], [51.4, 25], [51.4, 25.4], [51, 25.4], [51, 25]]]];
const bounds = { west: 51, south: 25, east: 51.4, north: 25.4 };
const pts = [
  { lat: 25.4, lon: 51 },
  { lat: 25.4, lon: 51.4 },
  { lat: 25, lon: 51 },
  { lat: 25, lon: 51.4 },
];

describe("heat field", () => {
  it("colours the ramp's end points exactly", () => {
    expect(heatRgb(10)).toEqual([134, 201, 183]);
    expect(heatRgb(32.1)).toEqual([200, 16, 46]);
    expect(heatRgb(50)).toEqual([91, 11, 31]);
  });

  it("knows land from sea", () => {
    expect(insideLand(51.2, 25.2, land)).toBe(true);
    expect(insideLand(51.6, 25.2, land)).toBe(false);
  });

  it("blends between grid points and stays within their range", () => {
    const g = buildGeometry(pts, land, 40, bounds);
    const f = fieldValues(g, [30, 30, 20, 20]); // hot north, cool south
    const north = sampleField(g, f, 51.2, 25.38)!;
    const middle = sampleField(g, f, 51.2, 25.2)!;
    const south = sampleField(g, f, 51.2, 25.02)!;
    expect(north).toBeGreaterThan(middle);
    expect(middle).toBeGreaterThan(south);
    expect(middle).toBeCloseTo(25, 0);
    expect(Math.max(north, south)).toBeLessThanOrEqual(30);
    expect(sampleField(g, f, 51.6, 25.2)).toBeNull(); // outside
  });

  it("skips missing values instead of treating them as zero", () => {
    const g = buildGeometry(pts, land, 20, bounds);
    const f = fieldValues(g, [30, null, 30, 30]);
    expect(sampleField(g, f, 51.38, 25.38)).toBeCloseTo(30, 5);
  });
});
