// Main areas of outdoor work, used for quick picks and the map's place list.
export const PLACES = [
  { name: "Doha", lat: 25.2854, lon: 51.531 },
  { name: "Lusail", lat: 25.42, lon: 51.49 },
  { name: "Al Wakrah", lat: 25.1715, lon: 51.6034 },
  { name: "Mesaieed", lat: 24.99, lon: 51.55 },
  { name: "Al Khor", lat: 25.684, lon: 51.505 },
  { name: "Ras Laffan", lat: 25.91, lon: 51.55 },
  { name: "Dukhan", lat: 25.43, lon: 50.79 },
];

/** Index of the nearest point (flat-earth distance is fine at this scale). */
export function nearestIndex(points: { lat: number; lon: number }[], lat: number, lon: number): number {
  const k = Math.cos((lat * Math.PI) / 180);
  let best = 0;
  let bd = Infinity;
  points.forEach((p, i) => {
    const d = ((p.lon - lon) * k) ** 2 + (p.lat - lat) ** 2;
    if (d < bd) {
      bd = d;
      best = i;
    }
  });
  return best;
}
