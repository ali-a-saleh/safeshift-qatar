"""Site planning: apply the work rules to the live forecast for any location in Qatar.

Given a latitude and longitude, find the nearest weather grid point (PostGIS), read its
hourly forecast, decide SAFE / CAUTION / STOP for every hour with safeshift.rules, and
summarise each day: hours per status, the hottest hour, and the longest safe window.

Forecast values are for the hour labelled by their timestamp; each one is treated as the
conditions for the hour starting at that time.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Engine, text

from safeshift.ingest.grid_setup import WEATHER_GRID
from safeshift.rules import QATAR_TZ, Decision, Status, assess_hour, longest_safe_window

MAX_DISTANCE_KM = 15.0  # farther than this from every grid point means outside Qatar
STALE_AFTER = timedelta(
    hours=18
)  # forecasts refresh every 6 hours; older means several missed runs


@dataclass(frozen=True)
class GridMatch:
    point_id: int
    lat: float
    lon: float
    distance_km: float


@dataclass(frozen=True)
class DayPlan:
    day: date
    hours: list[Decision]
    wbgt_by_hour: dict[datetime, float | None]

    @property
    def counts(self) -> dict[Status, int]:
        out = {s: 0 for s in Status}
        for d in self.hours:
            out[d.status] += 1
        return out

    @property
    def peak(self) -> tuple[datetime, float] | None:
        known = [(t, w) for t, w in self.wbgt_by_hour.items() if w is not None]
        return max(known, key=lambda tw: tw[1]) if known else None

    @property
    def best_window(self) -> tuple[datetime, datetime] | None:
        return longest_safe_window(self.hours)


@dataclass(frozen=True)
class SitePlan:
    requested: tuple[float, float]
    grid: GridMatch
    issued_at: datetime | None
    days: list[DayPlan]
    generated_at: datetime

    @property
    def is_stale(self) -> bool:
        return self.issued_at is not None and self.generated_at - self.issued_at > STALE_AFTER


def nearest_grid_point(engine: Engine, lat: float, lon: float) -> GridMatch:
    """Closest weather grid point, using the PostGIS KNN operator (<->) on the index."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT id, lat, lon,
                       ST_Distance(geom::geography,
                                   ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography)
                       / 1000.0 AS km
                FROM grid_point
                WHERE grid = :grid
                ORDER BY geom <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
                LIMIT 1
                """
            ),
            {"lat": lat, "lon": lon, "grid": WEATHER_GRID.name},
        ).one_or_none()
    if row is None:
        raise RuntimeError("the weather grid is empty; run setup-grid first")
    if row.km > MAX_DISTANCE_KM:
        raise ValueError(
            f"({lat}, {lon}) is {row.km:.0f} km from the nearest grid point; "
            "SafeShift only covers Qatar"
        )
    return GridMatch(row.id, row.lat, row.lon, float(row.km))


def plan_site(engine: Engine, lat: float, lon: float, *, now: datetime | None = None) -> SitePlan:
    """Hour-by-hour decisions for the rest of the forecast, grouped by Qatar date."""
    grid = nearest_grid_point(engine, lat, lon)
    generated_at = now or datetime.now(UTC)
    start = generated_at.replace(minute=0, second=0, microsecond=0)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT ts, GREATEST(wbgt, wbgt_corrected) AS wbgt, issued_at FROM weather_forecast
                WHERE point_id = :pid AND ts >= :start
                ORDER BY ts
                """
            ),
            {"pid": grid.point_id, "start": start},
        ).all()

    by_day: dict[date, list[tuple[Decision, float | None]]] = defaultdict(list)
    for r in rows:
        decision = assess_hour(r.ts, r.wbgt)
        by_day[decision.hour_start.date()].append((decision, r.wbgt))

    days = [
        DayPlan(
            day=d,
            hours=[dec for dec, _ in items],
            wbgt_by_hour={dec.hour_start: w for dec, w in items},
        )
        for d, items in sorted(by_day.items())
    ]
    issued = rows[0].issued_at.astimezone(QATAR_TZ) if rows else None
    return SitePlan((lat, lon), grid, issued, days, generated_at)


def format_window(day: date, window: tuple[datetime, datetime]) -> str:
    """'05:00-10:00', '04:00-24:00' when it runs to midnight, or 'all day'."""
    start, end = window
    if (start.hour, start.minute) == (0, 0) and end.date() > day:
        return "all day"
    end_text = "24:00" if end.date() > day else f"{end:%H:%M}"
    return f"{start:%H:%M}-{end_text}"


def format_plan(plan: SitePlan) -> str:
    """Plain-text report, as printed by the CLI."""
    g = plan.grid
    lines = [
        f"Site ({plan.requested[0]}, {plan.requested[1]}) -> grid point {g.point_id} "
        f"({g.lat}, {g.lon}), {g.distance_km:.1f} km away",
        f"Forecast issued {plan.issued_at:%Y-%m-%d %H:%M} Qatar time"
        if plan.issued_at
        else "No forecast stored for this point",
    ]
    if plan.is_stale:
        lines.append("WARNING: this forecast is more than 18 hours old; a refresh was missed.")
    symbol = {Status.SAFE: ".", Status.CAUTION: "c", Status.STOP: "X"}
    for day in plan.days:
        c = day.counts
        peak = day.peak
        window = day.best_window
        lines.append(
            f"{day.day:%a %d %b}: {c[Status.SAFE]} safe, {c[Status.CAUTION]} caution, "
            f"{c[Status.STOP]} stop"
            + (f" | peak WBGT {peak[1]:.1f} °C at {peak[0]:%H:%M}" if peak else "")
            + (f" | longest safe window {format_window(day.day, window)}" if window else "")
        )
        # One character per hour, starting at the first forecast hour of the day.
        first = day.hours[0].hour_start.hour
        lines.append(f"   {first:02d}h " + "".join(symbol[d.status] for d in day.hours))
    lines.append("Legend: . safe   c caution (WBGT 30.1-32.1 °C or missing)   X stop")
    return "\n".join(lines)
