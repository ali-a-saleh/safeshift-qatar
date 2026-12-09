// Heat colour ramp and the smooth WBGT field drawn over the map.
//
// The forecast exists only at grid points 0.1° apart. To draw a continuous surface we give
// every pixel of a small raster its 4 nearest grid points and inverse-distance weights,
// once. Each frame is then a weighted sum per pixel, cheap enough to animate. Pixels outside
// Qatar's coastline are transparent.

import { WBGT_LIMIT } from "./format";

/** WBGT (°C) → colour stops. Cool sea-glass to sand to orange, red at the legal limit. */
export const RAMP: [number, [number, number, number]][] = [
  [16, [134, 201, 183]], // #86C9B7
  [24, [207, 214, 160]],
  [27, [232, 196, 104]], // #E8C468
  [30.1, [238, 126, 30]], // #EE7E1E
  [WBGT_LIMIT, [200, 16, 46]], // #C8102E
  [36, [91, 11, 31]], // #5B0B1F
];

export function heatRgb(v: number): [number, number, number] {
  if (v <= RAMP[0][0]) return RAMP[0][1];
  for (let i = 1; i < RAMP.length; i++) {
    const [b, cb] = RAMP[i];
    if (v <= b) {
      const [a, ca] = RAMP[i - 1];
      const t = (v - a) / (b - a);
      return [0, 1, 2].map((k) => Math.round(ca[k] + t * (cb[k] - ca[k]))) as [number, number, number];
    }
  }
  return RAMP[RAMP.length - 1][1];
}

export const heatCss = (v: number | null) =>
  v === null ? "#9aa5a8" : `rgb(${heatRgb(v).join(" ")})`;

/** CSS gradient of the ramp between lo and hi, for legends. */
export function rampGradient(lo = 16, hi = 36, direction = "to right"): string {
  const stops = RAMP.map(([v, c]) => `rgb(${c.join(" ")}) ${(((v - lo) / (hi - lo)) * 100).toFixed(1)}%`);
  return `linear-gradient(${direction}, ${stops.join(", ")})`;
}

export type Bounds = { west: number; south: number; east: number; north: number };
export const FIELD_BOUNDS: Bounds = { west: 50.7, south: 24.4, east: 51.7, north: 26.2 };

type Ring = [number, number][];
export type LandShape = Ring[][]; // MultiPolygon coordinates

const K = 4;

/** Precomputed pixel → grid point weights for one raster size and set of points. */
export type FieldGeometry = {
  width: number;
  height: number;
  bounds: Bounds;
  /** For each land pixel: index into the image, K point indices, K weights. */
  pixel: Int32Array;
  idx: Int32Array;
  w: Float32Array;
};

function insideRing(x: number, y: number, ring: Ring): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export function insideLand(lon: number, lat: number, land: LandShape): boolean {
  return land.some((poly) => insideRing(lon, lat, poly[0]) && !poly.slice(1).some((hole) => insideRing(lon, lat, hole)));
}

export function buildGeometry(
  points: { lat: number; lon: number }[],
  land: LandShape,
  width = 200,
  bounds: Bounds = FIELD_BOUNDS,
): FieldGeometry {
  // Pixels are square in kilometres: a degree of longitude is cos(lat) shorter.
  const kmX = Math.cos((((bounds.north + bounds.south) / 2) * Math.PI) / 180);
  const height = Math.round((width * (bounds.north - bounds.south)) / ((bounds.east - bounds.west) * kmX));
  const pixel: number[] = [];
  const idx: number[] = [];
  const w: number[] = [];
  for (let row = 0; row < height; row++) {
    const lat = bounds.north - ((row + 0.5) / height) * (bounds.north - bounds.south);
    for (let col = 0; col < width; col++) {
      const lon = bounds.west + ((col + 0.5) / width) * (bounds.east - bounds.west);
      if (!insideLand(lon, lat, land)) continue;
      // K nearest points (simple partial sort; ~130 points).
      const best: [number, number][] = [];
      for (let p = 0; p < points.length; p++) {
        const dx = (points[p].lon - lon) * kmX;
        const dy = points[p].lat - lat;
        const d2 = dx * dx + dy * dy;
        if (best.length < K || d2 < best[K - 1][0]) {
          best.push([d2, p]);
          best.sort((a, b) => a[0] - b[0]);
          if (best.length > K) best.pop();
        }
      }
      const inv = best.map(([d2]) => 1 / Math.max(d2, 1e-8));
      const sum = inv.reduce((a, b) => a + b, 0);
      pixel.push(row * width + col);
      for (let k = 0; k < K; k++) {
        idx.push(best[k]?.[1] ?? best[0][1]);
        w.push((inv[k] ?? 0) / sum);
      }
    }
  }
  return {
    width,
    height,
    bounds,
    pixel: Int32Array.from(pixel),
    idx: Int32Array.from(idx),
    w: Float32Array.from(w),
  };
}

/** WBGT at each land pixel for one hour. Points with no value are skipped and the rest re-weighted. */
export function fieldValues(g: FieldGeometry, values: (number | null)[]): Float32Array {
  const out = new Float32Array(g.width * g.height).fill(Number.NaN);
  for (let i = 0; i < g.pixel.length; i++) {
    let s = 0;
    let ws = 0;
    for (let k = 0; k < K; k++) {
      const v = values[g.idx[i * K + k]];
      if (v === null || v === undefined) continue;
      s += v * g.w[i * K + k];
      ws += g.w[i * K + k];
    }
    if (ws > 0) out[g.pixel[i]] = s / ws;
  }
  return out;
}

/**
 * Paint the field into RGBA pixels. Where the field crosses the legal limit, the pixel is
 * drawn in ink, which traces the edge of the stop zone.
 */
export function paintField(g: FieldGeometry, field: Float32Array, rgba: Uint8ClampedArray, alpha = 205): void {
  rgba.fill(0);
  const { width, height } = g;
  for (let p = 0; p < field.length; p++) {
    const v = field[p];
    if (Number.isNaN(v)) continue;
    const o = p * 4;
    const row = (p / width) | 0;
    const col = p % width;
    const above = v > WBGT_LIMIT;
    let edge = false;
    if (above) {
      for (const q of [p - 1, p + 1, p - width, p + width]) {
        const r = (q / width) | 0;
        if (q < 0 || q >= width * height || (Math.abs(r - row) + Math.abs((q % width) - col) !== 1)) continue;
        const n = field[q];
        if (!Number.isNaN(n) && n <= WBGT_LIMIT) {
          edge = true;
          break;
        }
      }
    }
    const [r, gg, b] = edge ? [32, 10, 14] : heatRgb(v);
    rgba[o] = r;
    rgba[o + 1] = gg;
    rgba[o + 2] = b;
    rgba[o + 3] = edge ? 255 : alpha;
  }
}

/** Value of the field at a longitude/latitude, or null outside Qatar. */
export function sampleField(g: FieldGeometry, field: Float32Array, lon: number, lat: number): number | null {
  const { bounds: b, width, height } = g;
  const col = Math.floor(((lon - b.west) / (b.east - b.west)) * width);
  const row = Math.floor(((b.north - lat) / (b.north - b.south)) * height);
  if (col < 0 || col >= width || row < 0 || row >= height) return null;
  const v = field[row * width + col];
  return Number.isNaN(v) ? null : v;
}
