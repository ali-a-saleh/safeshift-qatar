# Data pipeline

## Grid

Two regular grids over Qatar, clipped with PostGIS to the country outline plus a coastal
buffer (so ports and coastal sites such as Ras Laffan and Mesaieed are covered):

| Grid | Spacing | Coastal buffer | Points | Used for |
| --- | --- | --- | --- | --- |
| `wx_0.10` | 0.1° (about 11 km) | 5 km | 131 | Weather, WBGT |
| `aq_0.25` | 0.25° (about 28 km) | 15 km | 32 | Dust and air quality (the CAMS model is ~45 km, so a finer grid adds nothing) |

## Tables

| Table | Contents |
| --- | --- |
| `boundary` | Qatar outline (geoBoundaries / OpenStreetMap) |
| `grid_point` | Grid points with PostGIS geometry and an `on_land` flag |
| `weather_hourly` | Hourly weather. `dataset = 1`: reanalysis (best estimate of what happened). `dataset = 2`: archived forecasts (what the model predicted), used to learn forecast error |
| `weather_forecast` | The latest 7-day forecast, replaced on every refresh |
| `air_quality_hourly` | Dust, PM10, PM2.5, aerosol optical depth, UV index; history and forecast |
| `station`, `station_obs` | Hamad (OTHH) and Doha (OTBD) airport observations: ground truth |
| `ingestion_run` | Every job: parameters, timing, requests, rows, rejected values, errors |

All timestamps are stored in UTC.

## Guarantees

- **Validated:** each value is checked against a physical range (`ingest/validate.py`).
  Impossible values are stored as NULL and counted in `ingestion_run.rows_rejected`.
- **Idempotent:** loads upsert on the primary key, so re-running never duplicates rows.
- **Resumable:** month-by-batch chunks that are already complete are skipped, so a
  backfill interrupted by a rate limit continues where it stopped.
- **Polite:** requests are batched (10 points per request) with pauses and retries on
  HTTP 429, to stay within Open-Meteo's free limits.

## What is loaded

Loaded into the hosted database (Neon, Frankfurt) on 6 December 2026, for
1 December 2025 to 30 November 2026:

| Data | Rows | Completeness | Values rejected |
| --- | --- | --- | --- |
| Weather, reanalysis | 1,147,560 | 100% (131 points x 8,760 hours) | 0 of 8,032,920 |
| Weather, archived forecasts | 1,147,560 | 100% | 0 |
| Dust and air quality | 280,320 | 100% (32 points x 8,760 hours) | 0 of 1,401,600 |
| Hamad airport (OTHH) observations | 8,732 | 99.7% of hours | 0 |
| Doha airport (OTBD) observations | 8,760 | 100% of hours | 0 |

Database size: 286 MB of the 1 GB free tier. The live 7-day forecast (22,008 weather rows,
3,840 air-quality rows) is replaced every 6 hours. GitHub often starts free scheduled jobs
hours late and sometimes skips them (in December 2026 only one of two daily runs happened),
so runs are frequent and the site planner warns when the forecast it uses is more than 18
hours old.

The archived forecast load was interrupted once and restarted; the resume logic skipped
the 61 chunks already complete and loaded the remaining 107.

## Data quirks found

- **Night-time radiation of -1 W/m²** in the live forecast (5 values out of 173,256 on
  6 December 2026). It is a rounding artefact meaning zero, so values between -5 and 0
  are set to 0 and counted separately; anything more negative is still rejected.
- **Open-Meteo snaps coordinates to its model grid**, so the returned latitude and
  longitude differ slightly from the requested point. Data is stored against the
  requested grid point.
- **WAQI** returned a station in Ruwais (UAE) as the nearest to central Doha, so it is
  not used as a Doha source.

## Commands

```bash
safeshift-ingest migrate
safeshift-ingest setup-grid
safeshift-ingest backfill-weather --dataset reanalysis --start 2025-12-01 --end 2026-11-30
safeshift-ingest backfill-weather --dataset historical-forecast --start 2025-12-01 --end 2026-11-30
safeshift-ingest backfill-air-quality --start 2025-12-01 --end 2026-11-30
safeshift-ingest backfill-stations --start 2025-12-01 --end 2026-11-30
safeshift-ingest refresh-forecasts
safeshift-ingest summary
```

On GitHub, the `Ingest` workflow runs the same commands against the hosted database
(`DATABASE_URL` secret) and refreshes forecasts every 6 hours.
