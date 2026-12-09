import type { Metadata } from "next";
import Link from "next/link";
import { Disclaimer } from "@/components/header";
import { WBGT_CAUTION, WBGT_LIMIT } from "@/lib/format";
import { rampGradient } from "@/lib/heat";

export const metadata: Metadata = { title: "How it works" };

const PARTS = [
  { share: 70, name: "Natural wet bulb", what: "A wet wick in the open air. Humidity and wind decide whether sweat can cool you.", colour: "#0D3540" },
  { share: 20, name: "Black globe", what: "A black copper ball in the sun. Sunshine and hot ground.", colour: "#C8102E" },
  { share: 10, name: "Air", what: "Ordinary air temperature in the shade.", colour: "#E8C468" },
];

const RULES = [
  {
    when: "1 June to 15 September, 10:00 to 15:30",
    then: "Stop",
    why: "Qatar's summer midday ban. Outdoor work stops whatever the weather.",
    level: "stop",
  },
  { when: `WBGT above ${WBGT_LIMIT} °C`, then: "Stop", why: "The legal limit at any time of year.", level: "stop" },
  {
    when: `WBGT from ${WBGT_CAUTION} to ${WBGT_LIMIT} °C`,
    then: "Take care",
    why: "SafeShift's own margin, because forecasts can be 1–2 °C out. Plan water, shade and rest.",
    level: "caution",
  },
  { when: "No WBGT for the hour", then: "Take care", why: "Missing data is never treated as safe.", level: "caution" },
  { when: "Otherwise", then: "Work", why: "Normal outdoor work.", level: "safe" },
] as const;

const LEVEL = { stop: "#B00D28", caution: "#8A5A00", safe: "#006B32" }; // text shades of the status colours

export default function About() {
  return (
    <>
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-10 sm:px-6">
        <h1 className="max-w-3xl font-condensed text-5xl leading-[1.02] font-bold">
          A heat forecast for every work site in Qatar
        </h1>
        <p className="mt-4 max-w-[62ch] text-xl leading-relaxed text-ink-soft">
          Qatar&apos;s law stops outdoor work when heat stress gets too high, but supervisors
          usually find out on the day. SafeShift forecasts it hour by hour up to six days ahead,
          so shifts can be planned around the dangerous hours.
        </p>

        <section className="mt-14">
          <h2 className="font-condensed text-3xl font-semibold">Heat stress is more than temperature</h2>
          <p className="mt-3 max-w-[66ch] text-lg leading-relaxed">
            The law uses the wet bulb globe temperature (WBGT). It mixes three readings, and humidity
            counts most, because sweat stops cooling you when the air is wet. A humid 38 °C morning
            can be more dangerous than a dry 45 °C afternoon.
          </p>
          <div className="mt-6 flex h-12 overflow-hidden rounded-md" role="img" aria-label="WBGT is 70% natural wet bulb, 20% black globe, 10% air temperature">
            {PARTS.map((p) => (
              <div
                key={p.name}
                className="flex items-center px-3 font-condensed text-xl font-semibold text-white"
                style={{ width: `${p.share}%`, background: p.colour, color: p.colour === "#E8C468" ? "#0D3540" : "#fff" }}
              >
                {p.share}%
              </div>
            ))}
          </div>
          <dl className="mt-4 grid gap-4 sm:grid-cols-3">
            {PARTS.map((p) => (
              <div key={p.name}>
                <dt className="font-semibold">{p.name}</dt>
                <dd className="text-ink-soft">{p.what}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-6 max-w-[66ch] text-lg leading-relaxed">
            Weather models don&apos;t forecast the globe or the wet wick, so SafeShift calculates
            them with the Liljegren model (Argonne National Laboratory, 2008), the method behind
            OSHA&apos;s calculator. On 608 test cases it matches OSHA&apos;s results to within
            0.001 °C.
          </p>
        </section>

        <section className="mt-14">
          <h2 className="font-condensed text-3xl font-semibold">How each hour gets its status</h2>
          <p className="mt-3 max-w-[66ch] text-lg">
            Every hour is checked against these rules. When several apply, the strictest wins.
          </p>
          <ol className="mt-5 divide-y divide-rule border-y border-rule">
            {RULES.map((r) => (
              <li key={r.when} className="grid gap-1 py-4 sm:grid-cols-[17rem_7rem_1fr] sm:items-baseline sm:gap-6">
                <span className="font-medium">{r.when}</span>
                <span className="font-condensed text-2xl font-semibold" style={{ color: LEVEL[r.level] }}>
                  {r.then}
                </span>
                <span className="text-ink-soft">{r.why}</span>
              </li>
            ))}
          </ol>
          <div className="mt-6">
            <div className="h-3 rounded-sm" style={{ background: rampGradient(16, 36) }} aria-hidden />
            <p className="mt-2 text-ink-soft">
              The map and charts colour WBGT on this scale, from cool sea-glass to the deep red above
              the {WBGT_LIMIT} °C limit.
            </p>
          </div>
        </section>

        <section className="mt-14">
          <h2 className="font-condensed text-3xl font-semibold">Where the numbers come from</h2>
          <ul className="mt-4 max-w-[66ch] list-disc space-y-2 pl-5 text-lg">
            <li>Hourly weather forecasts from Open-Meteo on a 0.1° grid (about 11 km) across Qatar, refreshed every 6 hours.</li>
            <li>Dust forecasts from the Copernicus Atmosphere Monitoring Service (CAMS).</li>
            <li>A year of past weather (ERA5 reanalysis) and observations from Hamad and Doha international airports, for checking accuracy.</li>
            <li>Qatar&apos;s coastline from geoBoundaries (OpenStreetMap contributors). Base map by OpenFreeMap.</li>
          </ul>
        </section>

        <section className="mt-14 rounded-lg border-l-4 border-caution bg-white/70 p-6">
          <h2 className="font-condensed text-3xl font-semibold">What it can&apos;t do</h2>
          <p className="mt-3 max-w-[66ch] text-lg leading-relaxed">
            SafeShift is a planning forecast. The law expects WBGT to be measured on site, and a
            forecast for an 11 km grid square can&apos;t see the shade of a building or the heat off
            fresh asphalt. See{" "}
            <Link href="/accuracy" className="underline">
              how accurate the forecast has been
            </Link>{" "}
            against what Doha&apos;s airports measured.
          </p>
        </section>

        <p className="mt-14 text-ink-soft">
          Built by Ali Saleh, Computer Science (Data Science) at Qatar University. The code, data
          pipeline and tests are{" "}
          <a href="https://github.com/ali-a-saleh/safeshift-qatar" className="text-ink underline">
            on GitHub
          </a>
          . <Link href="/plan" className="text-ink underline">Plan a site</Link> or go back to the{" "}
          <Link href="/" className="text-ink underline">map</Link>.
        </p>
      </main>
      <Disclaimer />
    </>
  );
}
