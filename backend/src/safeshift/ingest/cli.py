"""Command line for the ingestion pipeline.

Examples:
    safeshift-ingest migrate
    safeshift-ingest setup-grid
    safeshift-ingest backfill-weather --dataset reanalysis --start 2025-12-01 --end 2026-11-30
    safeshift-ingest backfill-air-quality --start 2025-12-01 --end 2026-11-30
    safeshift-ingest backfill-stations --start 2025-12-01 --end 2026-11-30
    safeshift-ingest refresh-forecasts
    safeshift-ingest summary
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from sqlalchemy import text

from safeshift.db import make_engine, migrate
from safeshift.ingest.grid_setup import STATIONS, setup
from safeshift.ingest.open_meteo import OpenMeteoClient
from safeshift.ingest.pipeline import (
    Dataset,
    RunStats,
    backfill_air_quality,
    backfill_weather,
    refresh_forecasts,
)
from safeshift.ingest.stations import backfill_stations
from safeshift.ingest.wbgt_job import compute_wbgt

WBGT_REPORT_SQL = """
WITH j AS (
    SELECT w.ts, g.lat, g.lon, g.on_land, x.wbgt, x.globe, x.natural_wet_bulb,
           w.temperature_2m AS t, w.relative_humidity_2m AS rh, w.wind_speed_10m AS ws,
           w.shortwave_radiation AS sw
    FROM wbgt_hourly x
    JOIN weather_hourly w USING (dataset, point_id, ts)
    JOIN grid_point g ON g.id = x.point_id
    WHERE x.dataset = 1
)
SELECT * FROM (
    SELECT to_char(ts AT TIME ZONE 'Asia/Qatar', 'YYYY-MM') AS month,
           count(*) FILTER (WHERE wbgt > 32.1) AS hours_over,
           round(100.0 * count(*) FILTER (WHERE wbgt > 32.1) / count(*), 1) AS pct_over,
           NULL::text AS detail
    FROM j GROUP BY 1
    UNION ALL
    SELECT to_char(ts AT TIME ZONE 'Asia/Qatar', 'YYYY-MM'), NULL, NULL,
           format('top: %s local, %s,%s land=%s  WBGT %s  Tg %s  Tnwb %s  T %s  RH %s  '
                  'wind10 %s  sun %s',
                  to_char(ts AT TIME ZONE 'Asia/Qatar', 'DD HH24:MI'), lat, lon, on_land,
                  round(wbgt::numeric, 1), round(globe::numeric, 1),
                  round(natural_wet_bulb::numeric, 1), round(t::numeric, 1), round(rh::numeric),
                  round(ws::numeric, 1), round(sw::numeric))
    FROM (
        SELECT *, row_number() OVER (
            PARTITION BY to_char(ts AT TIME ZONE 'Asia/Qatar', 'YYYY-MM') ORDER BY wbgt DESC
        ) AS rn
        FROM j
    ) ranked WHERE rn <= 3
) r ORDER BY month, detail NULLS FIRST
"""

SUMMARY_SQL = """
SELECT 'grid_point ' || grid AS item, count(*)::text AS value FROM grid_point GROUP BY grid
UNION ALL
SELECT 'weather_hourly dataset ' || dataset, count(*) || ' rows, '
       || min(ts)::date || ' to ' || max(ts)::date
FROM weather_hourly GROUP BY dataset
UNION ALL
SELECT 'air_quality_hourly forecast=' || is_forecast, count(*) || ' rows, '
       || min(ts)::date || ' to ' || max(ts)::date
FROM air_quality_hourly GROUP BY is_forecast
UNION ALL
SELECT 'wbgt_hourly dataset ' || dataset, count(*) || ' rows, '
       || round(min(wbgt)::numeric, 1) || ' to ' || round(max(wbgt)::numeric, 1) || ' °C'
FROM wbgt_hourly GROUP BY dataset
UNION ALL
SELECT 'weather_forecast', count(*) || ' rows' || coalesce(', issued ' || max(issued_at), '')
FROM weather_forecast
UNION ALL
SELECT 'station_obs ' || station_id, count(*) || ' rows, '
       || min(ts)::date || ' to ' || max(ts)::date
FROM station_obs GROUP BY station_id
UNION ALL
SELECT 'database size', pg_size_pretty(pg_database_size(current_database()))
"""


def _print_stats(stats: RunStats) -> None:
    v = stats.validation
    print(
        f"done: {stats.requests} requests, {stats.rows_upserted} rows upserted, "
        f"{stats.chunks_skipped} chunks already complete, "
        f"{v.rejected} of {v.checked} values rejected {v.rejected_by_column or ''}, "
        f"{v.clipped} small negatives set to 0"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="safeshift-ingest")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="apply database migrations")
    sub.add_parser("setup-grid", help="load boundary, stations and grids")

    for name in ("backfill-weather", "backfill-air-quality", "backfill-stations"):
        p = sub.add_parser(name)
        p.add_argument("--start", type=date.fromisoformat, required=True)
        p.add_argument("--end", type=date.fromisoformat, required=True)
        if name != "backfill-stations":
            p.add_argument("--batch-size", type=int, default=10)
            p.add_argument("--pause", type=float, default=3.0)
            p.add_argument("--no-resume", action="store_true")
        if name == "backfill-weather":
            p.add_argument(
                "--dataset", choices=["reanalysis", "historical-forecast"], required=True
            )

    p = sub.add_parser("compute-wbgt", help="compute WBGT from stored weather")
    p.add_argument("--dataset", choices=["reanalysis", "historical-forecast"], required=True)
    p.add_argument("--start", type=date.fromisoformat, required=True)
    p.add_argument("--end", type=date.fromisoformat, required=True)

    sub.add_parser("refresh-forecasts", help="replace the live forecast")
    p = sub.add_parser("plan-site", help="hourly safe/caution/stop plan for a location")
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)

    sub.add_parser("summary", help="print what the database holds")
    sub.add_parser("reset-wbgt", help="delete all stored WBGT (before recomputing)")
    sub.add_parser("wbgt-report", help="hours over 32.1 °C and extremes per month")
    sub.add_parser(
        "correct-forecasts",
        help="train the airport-calibrated correction, test it and apply it if it passes",
    )
    args = parser.parse_args(argv)

    if args.command == "migrate":
        migrate()
        print("migrations applied")
        return 0

    engine = make_engine()
    if args.command == "setup-grid":
        print(setup(engine))
        return 0
    if args.command == "summary":
        with engine.connect() as conn:
            for item, value in conn.execute(text(SUMMARY_SQL)):
                print(f"{item:40} {value}")
        return 0
    if args.command == "plan-site":
        from safeshift.planning import format_plan, plan_site

        print(format_plan(plan_site(engine, args.lat, args.lon)))
        return 0
    if args.command == "reset-wbgt":
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE wbgt_hourly"))  # frees the space immediately
        print("wbgt_hourly emptied")
        return 0
    if args.command == "wbgt-report":
        with engine.connect() as conn:
            for month, over, pct, detail in conn.execute(text(WBGT_REPORT_SQL)):
                print(
                    f"{month}  {detail}"
                    if detail
                    else f"{month}  {over} point-hours > 32.1 °C ({pct}%)"
                )
        return 0
    if args.command == "correct-forecasts":
        from safeshift.ml.correction import run  # needs the [ml] extra

        run(engine)
        return 0
    if args.command == "compute-wbgt":
        ds = Dataset.REANALYSIS if args.dataset == "reanalysis" else Dataset.HISTORICAL_FORECAST
        _print_stats(compute_wbgt(engine, ds, args.start, args.end))
        return 0
    if args.command == "backfill-stations":
        _print_stats(
            backfill_stations(engine, tuple(s for s, *_ in STATIONS), args.start, args.end)
        )
        return 0

    with OpenMeteoClient(timezone="GMT") as client:
        if args.command == "refresh-forecasts":
            stats = refresh_forecasts(engine, client)
        elif args.command == "backfill-weather":
            dataset = (
                Dataset.REANALYSIS if args.dataset == "reanalysis" else Dataset.HISTORICAL_FORECAST
            )
            stats = backfill_weather(
                engine, client, dataset, args.start, args.end,
                batch_size=args.batch_size, pause_seconds=args.pause, resume=not args.no_resume,
            )  # fmt: skip
        else:
            stats = backfill_air_quality(
                engine, client, args.start, args.end,
                batch_size=args.batch_size, pause_seconds=args.pause, resume=not args.no_resume,
            )  # fmt: skip
    _print_stats(stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
