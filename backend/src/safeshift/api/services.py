"""Queries behind the API responses. Routers stay thin; the logic lives here."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import Engine, text

from safeshift.api import schemas
from safeshift.ingest.grid_setup import AIR_QUALITY_GRID
from safeshift.planning import STALE_AFTER, DayPlan, GridMatch, nearest_grid_point

__all__ = [
    "forecast_for",
    "history_for",
    "map_at",
    "map_series",
    "map_times",
    "nearest_grid_point",
]
from safeshift.rules import QATAR_TZ, WBGT_LIMIT_C, Decision, Reason, Status, assess_hour

STATUS_NAME = {0: "safe", 1: "caution", 2: "stop"}


def _grid_out(g: GridMatch) -> schemas.GridPointOut:
    return schemas.GridPointOut(
        id=g.point_id, lat=g.lat, lon=g.lon, distance_km=round(g.distance_km, 2)
    )


def _round(v: float | None, digits: int = 1) -> float | None:
    return None if v is None else round(float(v), digits)


def _nearest_aq_point(engine: Engine, point_id: int) -> int | None:
    with engine.connect() as conn:
        return conn.execute(
            text(
                """
                SELECT aq.id FROM grid_point aq, grid_point wx
                WHERE wx.id = :pid AND aq.grid = :aq
                ORDER BY aq.geom <-> wx.geom LIMIT 1
                """
            ),
            {"pid": point_id, "aq": AIR_QUALITY_GRID.name},
        ).scalar_one_or_none()


def forecast_for(
    engine: Engine, lat: float, lon: float, now: datetime | None = None
) -> schemas.ForecastOut:
    """Hour-by-hour forecast and decisions for the grid point nearest (lat, lon)."""
    grid = nearest_grid_point(engine, lat, lon)  # ValueError outside Qatar
    now = now or datetime.now(UTC)
    start = now.replace(minute=0, second=0, microsecond=0)
    aq_point = _nearest_aq_point(engine, grid.point_id)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT f.ts, f.issued_at, GREATEST(f.wbgt, f.wbgt_corrected) AS wbgt,
                       f.wbgt AS wbgt_forecast, f.wbgt_corrected,
                       f.temperature_2m, f.relative_humidity_2m,
                       f.wind_speed_10m, f.shortwave_radiation, a.dust
                FROM weather_forecast f
                LEFT JOIN air_quality_hourly a ON a.point_id = :aq AND a.ts = f.ts
                WHERE f.point_id = :pid AND f.ts >= :start
                ORDER BY f.ts
                """
            ),
            {"pid": grid.point_id, "aq": aq_point, "start": start},
        ).all()

    hours: list[schemas.HourOut] = []
    by_day: dict[date, list[tuple[Decision, float | None]]] = defaultdict(list)
    for r in rows:
        d = assess_hour(r.ts, r.wbgt)
        by_day[d.hour_start.date()].append((d, r.wbgt))
        hours.append(
            schemas.HourOut(
                time=d.hour_start,
                status=STATUS_NAME[int(d.status)],
                reasons=d.reasons,
                wbgt=_round(r.wbgt),
                wbgt_forecast=_round(r.wbgt_forecast),
                wbgt_corrected=_round(r.wbgt_corrected),
                temperature=_round(r.temperature_2m),
                humidity=_round(r.relative_humidity_2m, 0),
                wind=_round(r.wind_speed_10m),
                solar=_round(r.shortwave_radiation, 0),
                dust=_round(r.dust, 0),
            )
        )

    days = []
    for day, items in sorted(by_day.items()):
        plan = DayPlan(day, [d for d, _ in items], {d.hour_start: w for d, w in items})
        c = plan.counts
        peak = plan.peak
        window = plan.best_window
        days.append(
            schemas.DayOut(
                date=day,
                safe_hours=c[Status.SAFE],
                caution_hours=c[Status.CAUTION],
                stop_hours=c[Status.STOP],
                peak_wbgt=_round(peak[1]) if peak else None,
                peak_time=peak[0] if peak else None,
                longest_safe_window=schemas.WindowOut(start=window[0], end=window[1])
                if window
                else None,
            )
        )

    issued = rows[0].issued_at.astimezone(QATAR_TZ) if rows else None
    return schemas.ForecastOut(
        grid_point=_grid_out(grid),
        issued_at=issued,
        stale=bool(issued and now - issued > STALE_AFTER),
        days=days,
        hours=hours,
    )


def map_times(engine: Engine, now: datetime | None = None) -> schemas.MapTimesOut:
    start = (now or datetime.now(UTC)).replace(minute=0, second=0, microsecond=0)
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT DISTINCT ts, issued_at FROM weather_forecast WHERE ts >= :s ORDER BY ts"),
            {"s": start},
        ).all()
    return schemas.MapTimesOut(
        issued_at=rows[0].issued_at.astimezone(QATAR_TZ) if rows else None,
        times=[r.ts.astimezone(QATAR_TZ) for r in rows],
    )


def map_series(engine: Engine, now: datetime | None = None) -> schemas.MapSeriesOut:
    """All forecast hours from now on, for every weather grid point, in one response."""
    start = (now or datetime.now(UTC)).replace(minute=0, second=0, microsecond=0)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT f.ts, f.issued_at, g.id, g.lat, g.lon,
                       GREATEST(f.wbgt, f.wbgt_corrected) AS wbgt
                FROM weather_forecast f JOIN grid_point g ON g.id = f.point_id
                WHERE f.ts >= :s ORDER BY f.ts, g.id
                """
            ),
            {"s": start},
        ).all()
    points: dict[int, schemas.SeriesPointOut] = {}
    for r in rows:
        points.setdefault(r.id, schemas.SeriesPointOut(id=r.id, lat=r.lat, lon=r.lon))
    col = {pid: i for i, pid in enumerate(points)}
    times: list[datetime] = []
    wbgt: list[list[float | None]] = []
    status: list[list[int]] = []
    ban: list[bool] = []
    for r in rows:
        if not times or times[-1] != r.ts:
            times.append(r.ts)
            wbgt.append([None] * len(points))
            status.append([int(Status.CAUTION)] * len(points))  # missing WBGT means caution
            ban.append(Reason.SUMMER_MIDDAY_BAN in assess_hour(r.ts, 20.0).reasons)
        d = assess_hour(r.ts, r.wbgt)
        wbgt[-1][col[r.id]] = _round(r.wbgt)
        status[-1][col[r.id]] = int(d.status)
    return schemas.MapSeriesOut(
        issued_at=rows[0].issued_at.astimezone(QATAR_TZ) if rows else None,
        points=list(points.values()),
        times=[t.astimezone(QATAR_TZ) for t in times],
        wbgt=wbgt,
        status=status,
        ban=ban,
    )


def map_at(engine: Engine, when: datetime) -> schemas.FeatureCollection | None:
    """WBGT and status at every weather grid point for the forecast hour `when`."""
    hour = when.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT g.id, g.lat, g.lon, g.on_land, GREATEST(f.wbgt, f.wbgt_corrected) AS wbgt,
                       f.temperature_2m,
                       f.relative_humidity_2m
                FROM weather_forecast f JOIN grid_point g ON g.id = f.point_id
                WHERE f.ts = :ts ORDER BY g.id
                """
            ),
            {"ts": hour},
        ).all()
    if not rows:
        return None
    features: list[dict[str, Any]] = []
    for r in rows:
        d = assess_hour(hour, r.wbgt)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r.lon, r.lat]},
                "properties": {
                    "point_id": r.id,
                    "on_land": r.on_land,
                    "wbgt": _round(r.wbgt),
                    "temperature": _round(r.temperature_2m),
                    "humidity": _round(r.relative_humidity_2m, 0),
                    "status": STATUS_NAME[int(d.status)],
                    "reasons": d.reasons,
                },
            }
        )
    return schemas.FeatureCollection(time=hour.astimezone(QATAR_TZ), features=features)


def history_for(
    engine: Engine, lat: float, lon: float, start: date, end: date
) -> schemas.HistoryOut:
    """Daily heat summary from the reanalysis (what actually happened), Qatar dates."""
    grid = nearest_grid_point(engine, lat, lon)
    lo = datetime.combine(start, datetime.min.time(), QATAR_TZ)
    hi = datetime.combine(end + timedelta(days=1), datetime.min.time(), QATAR_TZ)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT w.ts, x.wbgt, w.temperature_2m
                FROM weather_hourly w
                LEFT JOIN wbgt_hourly x USING (dataset, point_id, ts)
                WHERE w.dataset = 1 AND w.point_id = :pid AND w.ts >= :lo AND w.ts < :hi
                ORDER BY w.ts
                """
            ),
            {"pid": grid.point_id, "lo": lo, "hi": hi},
        ).all()
    days: dict[date, dict[str, Any]] = {}
    for r in rows:
        d = assess_hour(r.ts, r.wbgt)
        day = days.setdefault(
            d.hour_start.date(),
            {"max_wbgt": None, "max_temperature": None, "over": 0, "banned": 0},
        )
        if r.wbgt is not None:
            day["max_wbgt"] = max(day["max_wbgt"] or r.wbgt, r.wbgt)
            day["over"] += r.wbgt > WBGT_LIMIT_C
        if r.temperature_2m is not None:
            day["max_temperature"] = max(
                day["max_temperature"] or r.temperature_2m, r.temperature_2m
            )
        day["banned"] += "summer_midday_ban" in d.reasons
    return schemas.HistoryOut(
        grid_point=_grid_out(grid),
        days=[
            schemas.HistoryDayOut(
                date=k,
                max_wbgt=_round(v["max_wbgt"]),
                max_temperature=_round(v["max_temperature"]),
                hours_over_limit=v["over"],
                hours_banned=v["banned"],
            )
            for k, v in sorted(days.items())
        ],
    )
