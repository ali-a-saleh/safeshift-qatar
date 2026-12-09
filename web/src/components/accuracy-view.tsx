// The accuracy page's content. Server-rendered: no interaction needed, so no JavaScript.

import { type Accuracy, type Variant, type VariantName, VARIANT_LABEL } from "@/lib/accuracy";
import { STATUS, formatDay } from "@/lib/format";

const ORDER: VariantName[] = ["raw", "hourly_bias", "boosted", "deployed"];
const KINDS = ["safe", "caution", "stop"] as const;
const n = (v: number) => v.toLocaleString("en-GB");
const signed = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}`;

/** Observed status (rows) against forecast status (columns), as a grid of counts. */
export function Confusion({ v }: { v: Variant }) {
  const m = v.status.confusion;
  const max = Math.max(...m.flat());
  return (
    <div className="overflow-x-auto">
      <table className="border-separate border-spacing-1 text-center">
        <caption className="sr-only">Hours by observed and forecast status on the test period</caption>
        <thead>
          <tr>
            <td />
            <th colSpan={3} scope="colgroup" className="pb-1 font-medium text-ink-soft">
              Forecast said
            </th>
          </tr>
          <tr>
            <th scope="col" className="pr-3 text-left font-medium text-ink-soft">
              What happened
            </th>
            {KINDS.map((k) => (
              <th key={k} scope="col" className="w-24 font-condensed text-lg font-semibold" style={{ color: STATUS[k].ink }}>
                {STATUS[k].label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {KINDS.map((row, i) => (
            <tr key={row}>
              <th scope="row" className="pr-3 text-left font-condensed text-lg font-semibold" style={{ color: STATUS[row].ink }}>
                {STATUS[row].label}
              </th>
              {KINDS.map((col, j) => {
                const v2 = m[i][j];
                const right = i === j;
                const danger = j < i; // forecast milder than what happened
                return (
                  <td
                    key={col}
                    className="h-16 rounded-md font-condensed text-2xl font-semibold"
                    style={{
                      background: right
                        ? `rgb(0 132 61 / ${0.15 + 0.6 * (v2 / max)})`
                        : danger
                          ? `rgb(200 16 46 / ${v2 ? 0.12 + 0.5 * Math.sqrt(v2 / max) : 0.04})`
                          : `rgb(13 53 64 / ${v2 ? 0.06 + 0.3 * Math.sqrt(v2 / max) : 0.03})`,
                    }}
                    title={`${STATUS[row].label} happened, forecast said ${STATUS[col].label.toLowerCase()}: ${n(v2)} hours`}
                  >
                    {n(v2)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-sm text-ink-soft">
        Green: the forecast was right. Red: it was milder than what happened. Grey: it was stricter.
      </p>
    </div>
  );
}

/** Average WBGT error for each hour of the day. Above zero means the forecast ran hot. */
export function BiasByHour({ v }: { v: Variant }) {
  const W = 960;
  const H = 240;
  const pad = { l: 44, r: 10, t: 14, b: 30 };
  const vals = Array.from({ length: 24 }, (_, h) => v.wbgt_bias_by_hour[String(h)] ?? 0);
  const lim = Math.max(1.2, ...vals.map(Math.abs));
  const y = (x: number) => pad.t + ((lim - x) / (2 * lim)) * (H - pad.t - pad.b);
  const step = (W - pad.l - pad.r) / 24;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Average WBGT error by hour of day">
      {[-1, -0.5, 0, 0.5, 1].filter((t) => Math.abs(t) <= lim).map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#0D3540" strokeOpacity={t === 0 ? 0.6 : 0.08} />
          <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" fontSize={12} fill="#4B6A72">
            {t > 0 ? `+${t}` : t}
          </text>
        </g>
      ))}
      {vals.map((b, h) => {
        const top = Math.min(y(b), y(0));
        return (
          <g key={h}>
            <rect
              x={pad.l + h * step + step * 0.15}
              y={top}
              width={step * 0.7}
              height={Math.max(Math.abs(y(b) - y(0)), 1)}
              fill={b >= 0 ? "#EE7E1E" : "#86C9B7"}
            >
              <title>{`${String(h).padStart(2, "0")}:00, ${signed(b)} °C`}</title>
            </rect>
            {h % 3 === 0 && (
              <text x={pad.l + h * step + step / 2} y={H - 10} textAnchor="middle" fontSize={12} fill="#4B6A72">
                {String(h).padStart(2, "0")}:00
              </text>
            )}
          </g>
        );
      })}
      <text x={W - pad.r} y={pad.t + 10} textAnchor="end" fontSize={12} fill="#B4570A" fontWeight={600}>
        forecast too hot
      </text>
      <text x={W - pad.r} y={H - pad.b - 6} textAnchor="end" fontSize={12} fill="#2F7F6E" fontWeight={600}>
        forecast too cool
      </text>
    </svg>
  );
}

export function AccuracyView({ a }: { a: Accuracy }) {
  const v = a.report.variants;
  const raw = v?.raw;
  const used = a.deployed ? v?.deployed : raw;
  return (
    <div className="space-y-14">
      <div>
        <h1 className="max-w-3xl font-condensed text-5xl leading-[1.02] font-bold">
          {a.deployed ? "The airport-calibrated correction is in use" : "The raw forecast is in use"}
        </h1>
        <p className="mt-4 max-w-[64ch] text-xl leading-relaxed text-ink-soft">
          Every refresh, SafeShift checks its forecast against what Doha&apos;s two airports really
          measured, and tests whether a machine-learning correction would help.{" "}
          {a.deployed
            ? "The latest correction passed its test, so the site uses it."
            : "The latest correction did not pass its test, so the site uses the raw forecast."}
        </p>
      </div>

      {used && raw && (
        <>
          <section>
            <h2 className="font-condensed text-3xl font-semibold">How often the status was right</h2>
            <p className="mt-3 max-w-[66ch] text-lg leading-relaxed">
              On {n(a.report.test.rows)} test hours from {formatDay(a.report.test.start)} to{" "}
              {formatDay(a.report.test.end)} 2026, the forecast&apos;s status matched the airports&apos;{" "}
              {Math.round(used.status.accuracy * 100)}% of the time. Of the {n(used.status.stop_hours)} hours
              that needed work to stop, it said stop for {n(used.status.confusion[2][2])}, take care for{" "}
              {n(used.status.confusion[2][1])} and safe for {n(used.status.confusion[2][0])}.
            </p>
            <div className="mt-6">
              <Confusion v={used} />
            </div>
          </section>

          <section>
            <h2 className="font-condensed text-3xl font-semibold">Error through the day</h2>
            <p className="mt-3 max-w-[66ch] text-lg leading-relaxed">
              On average the forecast&apos;s WBGT was off by {used.wbgt.mae.toFixed(2)} °C. It runs
              hottest around midday, which errs on the safe side: it is more likely to call a stop
              too early than too late.
            </p>
            <div className="mt-4">
              <BiasByHour v={used} />
            </div>
          </section>
        </>
      )}

      {v && (
        <section>
          <h2 className="font-condensed text-3xl font-semibold">What the correction tried</h2>
          <p className="mt-3 max-w-[66ch] text-lg leading-relaxed">
            Each version was trained on the hours before {formatDay(a.report.test.start)} and judged on
            the test period. A correction is used only if it misses no more stop hours than the raw
            forecast and is more accurate overall, and it may raise a warning but never lower one.
          </p>
          <div className="mt-5 overflow-x-auto">
            <table className="w-full min-w-[44rem] text-left text-[15px]">
              <thead className="text-ink-soft">
                <tr className="border-b border-rule">
                  <th className="py-2 pr-4 font-medium">Version</th>
                  <th className="py-2 pr-4 text-right font-medium">WBGT error</th>
                  <th className="py-2 pr-4 text-right font-medium">Temperature error</th>
                  <th className="py-2 pr-4 text-right font-medium">Dewpoint error</th>
                  <th className="py-2 pr-4 text-right font-medium">Missed stops</th>
                  <th className="py-2 text-right font-medium">Early stops</th>
                </tr>
              </thead>
              <tbody>
                {ORDER.filter((k) => v[k]).map((k) => {
                  const x = v[k]!;
                  return (
                    <tr key={k} className="border-b border-rule/60">
                      <th scope="row" className="py-2 pr-4 font-medium">
                        {VARIANT_LABEL[k]}
                      </th>
                      <td className="py-2 pr-4 text-right">{x.wbgt.mae.toFixed(2)} °C</td>
                      <td className="py-2 pr-4 text-right">{x.temperature.mae.toFixed(2)} °C</td>
                      <td className="py-2 pr-4 text-right">{x.dewpoint.mae.toFixed(2)} °C</td>
                      <td className="py-2 pr-4 text-right">
                        {n(x.status.missed_stop)} of {n(x.status.stop_hours)}
                      </td>
                      <td className="py-2 text-right">{n(x.status.false_stop)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-ink-soft">
            Errors are mean absolute errors. Early stops: hours the forecast said stop when the airports
            did not need one.
          </p>
        </section>
      )}

      <section className="rounded-lg border-l-4 border-caution bg-white/70 p-6">
        <h2 className="font-condensed text-3xl font-semibold">What these numbers can&apos;t tell you</h2>
        <ul className="mt-3 max-w-[66ch] list-disc space-y-2 pl-5 text-lg">
          <li>Both airports ({a.report.stations.join(" and ")}) are in Doha, a few kilometres apart. Accuracy inland is not measured.</li>
          <li>Airports don&apos;t measure sunshine, so &ldquo;observed&rdquo; WBGT uses their measured temperature, humidity and wind with a reanalysis estimate of sunshine.</li>
          <li>The test covers one autumn. Status here comes from WBGT alone; the summer midday ban is a calendar rule and always applies.</li>
        </ul>
      </section>

      <p className="text-sm text-ink-soft">
        Latest run {new Date(a.created_at).toLocaleString("en-GB", { timeZone: "Asia/Qatar", dateStyle: "medium", timeStyle: "short" })} Qatar time.
        Trained on {n(a.report.train.rows)} airport hours.
      </p>
    </div>
  );
}
