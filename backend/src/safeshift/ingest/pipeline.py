"""Ingestion jobs: backfill history, refresh forecasts, load station observations.

Every job is idempotent (re-running upserts the same rows) and resumable (chunks
already complete in the database are skipped), and is recorded in ingestion_run.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from enum import IntEnum
from typing import Any

from sqlalchemy import Connection, Engine, Table, select, text
from sqlalchemy.dialects.postgresql import insert

from safeshift.db.tables import (
    AIR_QUALITY_COLUMNS,
    WEATHER_COLUMNS,
    air_quality_hourly,
    grid_point,
    weather_forecast,
    weather_hourly,
)
from safeshift.ingest.grid import chunked
from safeshift.ingest.grid_setup import AIR_QUALITY_GRID, WEATHER_GRID
from safeshift.ingest.open_meteo import WEATHER_VARIABLES, HourlySeries, OpenMeteoClient
from safeshift.ingest.validate import ValidationReport, clean_row


class Dataset(IntEnum):
    REANALYSIS = 1
    HISTORICAL_FORECAST = 2


@dataclass(frozen=True)
class Point:
    id: int
    lat: float
    lon: float


@dataclass
class RunStats:
    requests: int = 0
    rows_upserted: int = 0
    chunks_skipped: int = 0
    validation: ValidationReport = field(default_factory=ValidationReport)


# --------------------------------------------------------------------------- helpers


def month_chunks(start: date, end: date) -> list[tuple[date, date]]:
    """Split [start, end] into calendar-month pieces (inclusive bounds)."""
    if end < start:
        raise ValueError("end date is before start date")
    chunks: list[tuple[date, date]] = []
    current = start
    while current <= end:
        next_month = (current.replace(day=1) + timedelta(days=32)).replace(day=1)
        chunk_end = min(end, next_month - timedelta(days=1))
        chunks.append((current, chunk_end))
        current = chunk_end + timedelta(days=1)
    return chunks


def load_points(conn: Connection, grid: str) -> list[Point]:
    rows = conn.execute(
        select(grid_point.c.id, grid_point.c.lat, grid_point.c.lon)
        .where(grid_point.c.grid == grid)
        .order_by(grid_point.c.id)
    ).all()
    if not rows:
        raise RuntimeError(f"grid {grid!r} is empty; run the setup-grid command first")
    return [Point(r.id, r.lat, r.lon) for r in rows]


def as_utc(ts: datetime) -> datetime:
    # Ingestion requests timezone=GMT, so naive timestamps are UTC.
    return ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)


def series_rows(
    series: HourlySeries,
    point_id: int,
    columns: tuple[str, ...],
    report: ValidationReport,
    extra: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    rows = []
    for i, ts in enumerate(series.time):
        raw = {c: series.values.get(c, [None] * len(series.time))[i] for c in columns}
        cleaned = clean_row(raw, columns, report)
        if all(v is None for v in cleaned.values()):
            continue  # nothing usable for this hour
        rows.append({"point_id": point_id, "ts": as_utc(ts), **cleaned, **(extra or {})})
    return rows


def upsert(conn: Connection, table: Table, rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    stmt = insert(table)
    keys = {c.name for c in table.primary_key.columns}
    update = {c: stmt.excluded[c] for c in rows[0] if c not in keys}
    conn.execute(stmt.on_conflict_do_update(index_elements=list(keys), set_=update), rows)
    return len(rows)


def expected_hours(start: date, end: date) -> int:
    return ((end - start).days + 1) * 24


@contextmanager
def tracked_run(engine: Engine, job: str, params: dict[str, Any]) -> Iterator[RunStats]:
    """Record the job in ingestion_run, with its outcome, even if it fails."""
    with engine.begin() as conn:
        run_id = conn.execute(
            text("INSERT INTO ingestion_run (job, params) VALUES (:job, :params) RETURNING id"),
            {"job": job, "params": json.dumps(params, default=str)},
        ).scalar_one()
    stats = RunStats()
    status, error = "success", None
    try:
        yield stats
    except BaseException as exc:
        status, error = ("partial" if stats.rows_upserted else "failed"), repr(exc)[:2000]
        raise
    finally:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE ingestion_run
                    SET finished_at = now(), status = :status, requests = :requests,
                        rows_upserted = :rows, rows_rejected = :rejected, error = :error
                    WHERE id = :id
                    """
                ),
                {
                    "id": run_id,
                    "status": status,
                    "requests": stats.requests,
                    "rows": stats.rows_upserted,
                    "rejected": stats.validation.rejected,
                    "error": error,
                },
            )


class _RowView:
    """Attribute access over a row dict plus coordinates, for the WBGT calculator."""

    def __init__(self, row: dict[str, Any], lat: float, lon: float) -> None:
        self.__dict__.update(row)
        self.lat, self.lon = lat, lon


# --------------------------------------------------------------------------- jobs


def _backfill(
    engine: Engine,
    *,
    job: str,
    grid: str,
    start: date,
    end: date,
    batch_size: int,
    pause_seconds: float,
    resume: bool,
    fetch: Callable[[list[tuple[float, float]], date, date], list[HourlySeries]],
    count_sql: str,
    count_params: dict[str, Any],
    table: Table,
    columns: tuple[str, ...],
    extra: dict[str, Any],
    client: OpenMeteoClient,
    log: Callable[[str], None],
) -> RunStats:
    params = {"grid": grid, "start": start, "end": end, "batch_size": batch_size} | extra
    with tracked_run(engine, job, params) as stats:
        with engine.connect() as conn:
            points = load_points(conn, grid)
        batches = chunked(points, batch_size)
        chunks = month_chunks(start, end)
        log(f"{job}: {len(points)} points, {len(batches)} batches x {len(chunks)} months")
        for chunk_start, chunk_end in chunks:
            for batch in batches:
                ids = [p.id for p in batch]
                if resume:
                    with engine.connect() as conn:
                        have = conn.execute(
                            text(count_sql),
                            count_params
                            | {
                                "ids": ids,
                                "start": datetime.combine(chunk_start, datetime.min.time(), UTC),
                                "end": datetime.combine(
                                    chunk_end + timedelta(days=1), datetime.min.time(), UTC
                                ),
                            },
                        ).scalar_one()
                    if have >= expected_hours(chunk_start, chunk_end) * len(batch):
                        stats.chunks_skipped += 1
                        continue
                before = client.requests_made
                series_list = fetch([(p.lat, p.lon) for p in batch], chunk_start, chunk_end)
                stats.requests += client.requests_made - before
                if len(series_list) != len(batch):
                    raise RuntimeError(f"asked for {len(batch)} points, got {len(series_list)}")
                report = ValidationReport()
                rows = [
                    row
                    for point, series in zip(batch, series_list, strict=True)
                    for row in series_rows(series, point.id, columns, report, extra)
                ]
                with engine.begin() as conn:
                    stats.rows_upserted += upsert(conn, table, rows)
                stats.validation.merge(report)
                log(
                    f"  {chunk_start}..{chunk_end} points {ids[0]}-{ids[-1]}: "
                    f"{len(rows)} rows, {report.rejected} values rejected"
                )
                time.sleep(pause_seconds)  # stay well inside Open-Meteo's free limits
    return stats


def backfill_weather(
    engine: Engine,
    client: OpenMeteoClient,
    dataset: Dataset,
    start: date,
    end: date,
    *,
    batch_size: int = 10,
    pause_seconds: float = 3.0,
    resume: bool = True,
    log: Callable[[str], None] = print,
) -> RunStats:
    fetch = client.archive if dataset is Dataset.REANALYSIS else client.historical_forecast
    return _backfill(
        engine,
        job=f"backfill_weather_{dataset.name.lower()}",
        grid=WEATHER_GRID.name,
        start=start,
        end=end,
        batch_size=batch_size,
        pause_seconds=pause_seconds,
        resume=resume,
        fetch=lambda pts, s, e: fetch(pts, s, e, WEATHER_VARIABLES),
        count_sql="""
            SELECT count(*) FROM weather_hourly
            WHERE dataset = :dataset AND point_id = ANY(:ids) AND ts >= :start AND ts < :end
        """,
        count_params={"dataset": int(dataset)},
        table=weather_hourly,
        columns=WEATHER_COLUMNS,
        extra={"dataset": int(dataset)},
        client=client,
        log=log,
    )


def backfill_air_quality(
    engine: Engine,
    client: OpenMeteoClient,
    start: date,
    end: date,
    *,
    batch_size: int = 10,
    pause_seconds: float = 3.0,
    resume: bool = True,
    log: Callable[[str], None] = print,
) -> RunStats:
    return _backfill(
        engine,
        job="backfill_air_quality",
        grid=AIR_QUALITY_GRID.name,
        start=start,
        end=end,
        batch_size=batch_size,
        pause_seconds=pause_seconds,
        resume=resume,
        fetch=lambda pts, s, e: client.air_quality(pts, start=s, end=e),
        count_sql="""
            SELECT count(*) FROM air_quality_hourly
            WHERE NOT is_forecast AND point_id = ANY(:ids) AND ts >= :start AND ts < :end
        """,
        count_params={},
        table=air_quality_hourly,
        columns=AIR_QUALITY_COLUMNS,
        extra={"is_forecast": False},
        client=client,
        log=log,
    )


def refresh_forecasts(
    engine: Engine,
    client: OpenMeteoClient,
    *,
    weather_days: int = 7,
    air_quality_days: int = 5,
    batch_size: int = 25,
    pause_seconds: float = 2.0,
    log: Callable[[str], None] = print,
) -> RunStats:
    """Replace the live weather forecast and add the air-quality forecast."""
    params = {"weather_days": weather_days, "air_quality_days": air_quality_days}
    with tracked_run(engine, "refresh_forecasts", params) as stats:
        issued_at = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        with engine.connect() as conn:
            wx_points = load_points(conn, WEATHER_GRID.name)
            aq_points = load_points(conn, AIR_QUALITY_GRID.name)

        weather_rows: list[dict[str, Any]] = []
        for batch in chunked(wx_points, batch_size):
            before = client.requests_made
            series_list = client.forecast([(p.lat, p.lon) for p in batch], days=weather_days)
            stats.requests += client.requests_made - before
            for point, series in zip(batch, series_list, strict=True):
                weather_rows += series_rows(
                    series, point.id, WEATHER_COLUMNS, stats.validation, {"issued_at": issued_at}
                )
            time.sleep(pause_seconds)

        aq_rows: list[dict[str, Any]] = []
        for batch in chunked(aq_points, batch_size):
            before = client.requests_made
            series_list = client.air_quality([(p.lat, p.lon) for p in batch], days=air_quality_days)
            stats.requests += client.requests_made - before
            for point, series in zip(batch, series_list, strict=True):
                aq_rows += series_rows(
                    series, point.id, AIR_QUALITY_COLUMNS, stats.validation, {"is_forecast": True}
                )
            time.sleep(pause_seconds)

        # Add WBGT to every forecast hour (same model as the history).
        if weather_rows:
            from safeshift.ingest.wbgt_job import compute_for_rows

            coords = {p.id: (p.lat, p.lon) for p in wx_points}
            view = [_RowView(r, *coords[r["point_id"]]) for r in weather_rows]
            result = compute_for_rows(view)
            for i, r in enumerate(weather_rows):
                for name, values in (
                    ("wbgt", result.wbgt),
                    ("globe", result.globe),
                    ("natural_wet_bulb", result.natural_wet_bulb),
                ):
                    v = float(values[i])
                    r[name] = None if v != v else round(v, 2)  # NaN check

        # Swap the whole forecast in one transaction so readers never see half of it.
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM weather_forecast"))
            stats.rows_upserted += upsert(conn, weather_forecast, weather_rows)
            # Forecast rows never overwrite history already stored for the same hour.
            stmt = insert(air_quality_hourly)
            if aq_rows:
                conn.execute(
                    stmt.on_conflict_do_update(
                        index_elements=["point_id", "ts"],
                        set_={c: stmt.excluded[c] for c in AIR_QUALITY_COLUMNS},
                        where=air_quality_hourly.c.is_forecast,
                    ),
                    aq_rows,
                )
                stats.rows_upserted += len(aq_rows)
        log(f"forecast: {len(weather_rows)} weather rows, {len(aq_rows)} air-quality rows")
    return stats
