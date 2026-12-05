"""Airport observations (METAR) from the Iowa Environmental Mesonet archive.

IEM keeps decoded METAR history for airports worldwide:
https://mesonet.agron.iastate.edu/request/download.phtml
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import Engine

from safeshift.db.tables import station_obs
from safeshift.ingest.pipeline import RunStats, tracked_run, upsert
from safeshift.ingest.validate import ValidationReport, clean_value

IEM_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
FIELDS = {"tmpc": "temperature_c", "dwpc": "dewpoint_c", "sknt": "wind_speed_kt"}


def parse_iem_csv(body: str, report: ValidationReport) -> list[dict[str, Any]]:
    """Parse IEM 'onlycomma' CSV. Keeps one report per hour: the one closest to :00."""
    best: dict[tuple[str, datetime], tuple[int, dict[str, Any]]] = {}
    for record in csv.DictReader(io.StringIO(body)):
        try:
            valid = datetime.strptime(record["valid"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
        except (KeyError, ValueError):
            continue
        # Round to the nearest hour; METARs are usually issued at :00 or :30.
        hour = (valid + timedelta(minutes=30)).replace(minute=0)
        distance = abs(int((valid - hour).total_seconds()))
        row: dict[str, Any] = {"station_id": record["station"], "ts": hour}
        for src, dst in FIELDS.items():
            raw = record.get(src, "M")
            value = None if raw in ("M", "T", "", None) else float(raw)
            row[dst] = clean_value(dst, value, report)
        if all(row[c] is None for c in FIELDS.values()):
            continue
        key = (row["station_id"], hour)
        if key not in best or distance < best[key][0]:
            best[key] = (distance, row)
    return [row for _, row in sorted(best.values(), key=lambda x: (x[1]["station_id"], x[1]["ts"]))]


def backfill_stations(
    engine: Engine,
    stations: tuple[str, ...],
    start: date,
    end: date,
    *,
    http: httpx.Client | None = None,
    log: Callable[[str], None] = print,
) -> RunStats:
    params = {"stations": stations, "start": start, "end": end}
    client = http or httpx.Client(timeout=120)
    with tracked_run(engine, "backfill_stations", params) as stats:
        query: list[tuple[str, str | int | float | bool | None]] = [
            ("station", s) for s in stations
        ]
        query += [("data", f) for f in FIELDS]
        end_excl = end + timedelta(days=1)
        query += [
            ("year1", start.year), ("month1", start.month), ("day1", start.day),
            ("year2", end_excl.year), ("month2", end_excl.month), ("day2", end_excl.day),
            ("tz", "Etc/UTC"), ("format", "onlycomma"), ("latlon", "no"),
            ("missing", "M"), ("trace", "T"), ("direct", "no"),
            ("report_type", 3), ("report_type", 4),
        ]  # fmt: skip
        response = client.get(IEM_URL, params=query)
        stats.requests += 1
        response.raise_for_status()
        rows = parse_iem_csv(response.text, stats.validation)
        with engine.begin() as conn:
            stats.rows_upserted += upsert(conn, station_obs, rows)
        log(f"stations {','.join(stations)}: {len(rows)} hourly observations")
    return stats
