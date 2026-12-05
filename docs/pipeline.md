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

## Size

Measured locally: about 109 bytes per hourly weather row including the index. A year of
both weather datasets for 131 points is about 250 MB, plus about 30 MB for air quality,
which fits Neon's 1 GB free tier.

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
(`DATABASE_URL` secret) and refreshes forecasts every morning.
