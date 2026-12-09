// Link-preview image (LinkedIn, WhatsApp, CVs). Generated at build time.

import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ImageResponse } from "next/og";
import { RAMP } from "@/lib/heat";

export const alt = "SafeShift Qatar: hour-by-hour heat-stress forecasts for outdoor work in Qatar";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const fonts = join(process.cwd(), "node_modules/@fontsource");
const condensed = readFile(join(fonts, "barlow-condensed/files/barlow-condensed-latin-700-normal.woff"));
const body = readFile(join(fonts, "barlow/files/barlow-latin-500-normal.woff"));

// A day's heat curve, drawn as the heat strip: cool at night, peaking after midday.
const BARS = Array.from({ length: 48 }, (_, i) => {
  const hour = (i / 2) % 24;
  const wbgt = 22 + 13 * Math.max(0, Math.sin((Math.PI * (hour - 6)) / 14));
  return wbgt;
});

function colour(v: number): string {
  for (let i = 1; i < RAMP.length; i++) {
    const [b, cb] = RAMP[i];
    if (v <= b) {
      const [a, ca] = RAMP[i - 1];
      const t = Math.max(0, (v - a) / (b - a));
      return `rgb(${ca.map((c, k) => Math.round(c + t * (cb[k] - c))).join(",")})`;
    }
  }
  return `rgb(${RAMP[RAMP.length - 1][1].join(",")})`;
}

export default async function Image() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: "#0D3540", padding: "64px 72px", color: "white" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <svg width="64" height="64" viewBox="0 0 32 32">
            <path d="M16 3 L30 27.5 H2 Z" fill="#F2A900" stroke="#F2A900" strokeWidth="3" strokeLinejoin="round" />
            <circle cx="16" cy="19" r="4.2" fill="#0D3540" />
          </svg>
          <div style={{ fontFamily: "Condensed", fontSize: 52, display: "flex" }}>
            SafeShift <span style={{ color: "rgba(255,255,255,0.6)", marginLeft: 14 }}>Qatar</span>
          </div>
        </div>
        <div style={{ fontFamily: "Condensed", fontSize: 92, lineHeight: 1, marginTop: 48, maxWidth: 980 }}>
          When can your crew work outside?
        </div>
        <div style={{ fontFamily: "Body", fontSize: 32, marginTop: 24, color: "rgba(255,255,255,0.75)", maxWidth: 940 }}>
          Hour-by-hour heat-stress forecasts for every work site in Qatar, checked against the law.
        </div>
        <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 96, marginTop: "auto" }}>
          {BARS.map((v, i) => (
            <div key={i} style={{ flex: 1, height: `${18 + ((v - 22) / 13) * 78}px`, background: colour(v), borderRadius: 2 }} />
          ))}
        </div>
      </div>
    ),
    {
      ...size,
      fonts: [
        { name: "Condensed", data: await condensed, weight: 700, style: "normal" },
        { name: "Body", data: await body, weight: 500, style: "normal" },
      ],
    },
  );
}
