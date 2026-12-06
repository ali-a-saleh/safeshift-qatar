"""Compute WBGT from stored hourly weather and save it."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import Engine, text

from safeshift.db.tables import WBGT_COLUMNS, wbgt_hourly
from safeshift.ingest.pipeline import Dataset, RunStats, month_chunks, tracked_run, upsert
from safeshift.wbgt import WBGTResult, liljegren_wbgt

INPUT_COLUMNS = (
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "shortwave_radiation",
    "surface_pressure",
)


def compute_for_rows(rows: Sequence[Any]) -> WBGTResult:
    """rows need .ts, .lat, .lon and the INPUT_COLUMNS. Missing inputs give NaN."""

    def col(name: str) -> np.ndarray:
        return np.array([getattr(r, name) for r in rows], dtype=np.float64)

    times = np.array(
        [r.ts.astimezone(UTC).replace(tzinfo=None) for r in rows], dtype="datetime64[s]"
    )
    return liljegren_wbgt(
        times,
        col("lat"),
        col("lon"),
        col("temperature_2m"),
        col("relative_humidity_2m"),
        col("wind_speed_10m"),  # Open-Meteo 10 m wind, requested in m/s
        col("shortwave_radiation"),
        col("surface_pressure"),
    )


def _rounded(values: np.ndarray, i: int) -> float | None:
    v = values[i]
    return None if np.isnan(v) else round(float(v), 2)


def compute_wbgt(
    engine: Engine,
    dataset: Dataset,
    start: date,
    end: date,
    *,
    log: Callable[[str], None] = print,
) -> RunStats:
    """Compute and upsert WBGT for every stored weather hour in [start, end]."""
    params = {"dataset": int(dataset), "start": start, "end": end}
    with tracked_run(engine, f"compute_wbgt_{dataset.name.lower()}", params) as stats:
        for chunk_start, chunk_end in month_chunks(start, end):
            lo = datetime.combine(chunk_start, datetime.min.time(), UTC)
            hi = datetime.combine(chunk_end + timedelta(days=1), datetime.min.time(), UTC)
            with engine.connect() as conn:
                rows = conn.execute(
                    text(
                        f"""
                        SELECT w.point_id, w.ts, g.lat, g.lon, {", ".join("w." + c for c in INPUT_COLUMNS)}
                        FROM weather_hourly w JOIN grid_point g ON g.id = w.point_id
                        WHERE w.dataset = :dataset AND w.ts >= :lo AND w.ts < :hi
                        """  # noqa: E501
                    ),
                    {"dataset": int(dataset), "lo": lo, "hi": hi},
                ).all()
            if not rows:
                continue
            result = compute_for_rows(rows)
            out = [
                {
                    "dataset": int(dataset),
                    "point_id": r.point_id,
                    "ts": r.ts,
                    "wbgt": _rounded(result.wbgt, i),
                    "globe": _rounded(result.globe, i),
                    "natural_wet_bulb": _rounded(result.natural_wet_bulb, i),
                }
                for i, r in enumerate(rows)
            ]
            failed = int(np.isnan(result.wbgt).sum())
            stats.validation.rejected += failed  # inputs missing or solver did not converge
            stats.validation.checked += len(rows)
            with engine.begin() as conn:
                stats.rows_upserted += upsert(conn, wbgt_hourly, out)
            log(
                f"  {chunk_start}..{chunk_end}: {len(rows)} hours, "
                f"WBGT {np.nanmin(result.wbgt):.1f}..{np.nanmax(result.wbgt):.1f} °C, "
                f"{failed} without a value"
            )
    return stats


__all__ = ["WBGT_COLUMNS", "compute_for_rows", "compute_wbgt"]
