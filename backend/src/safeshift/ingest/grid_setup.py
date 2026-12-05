"""Load the Qatar boundary and create the weather and air-quality grids in PostGIS."""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Engine, text

from safeshift.db import BACKEND_DIR
from safeshift.ingest.grid import qatar_grid

BOUNDARY_FILE = BACKEND_DIR / "data" / "qatar_adm0_geoboundaries.geojson"
BOUNDARY_SOURCE = "geoBoundaries gbOpen QAT ADM0 (OpenStreetMap contributors)"
BOUNDARY_LICENSE = "ODbL 1.0"


@dataclass(frozen=True)
class GridSpec:
    name: str
    step_deg: float
    coastal_buffer_m: float  # keep sea points this close to land (ports, coastal sites)


WEATHER_GRID = GridSpec("wx_0.10", 0.10, 5_000)
AIR_QUALITY_GRID = GridSpec("aq_0.25", 0.25, 15_000)

STATIONS = (
    ("OTHH", "Hamad International Airport", 25.2731, 51.6081),
    ("OTBD", "Doha International Airport", 25.2611, 51.5651),
)


def load_boundary(engine: Engine) -> None:
    geometry = json.loads(BOUNDARY_FILE.read_text())["features"][0]["geometry"]
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO boundary (name, source, license, geom)
                VALUES ('Qatar', :source, :license,
                        ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(:geojson), 4326)))
                ON CONFLICT (name) DO UPDATE
                SET source = EXCLUDED.source, license = EXCLUDED.license, geom = EXCLUDED.geom
                """
            ),
            {
                "source": BOUNDARY_SOURCE,
                "license": BOUNDARY_LICENSE,
                "geojson": json.dumps(geometry),
            },
        )


def build_grid(engine: Engine, spec: GridSpec) -> int:
    """Insert grid points on land or within the coastal buffer. Returns points kept."""
    candidates = [{"lat": p.lat, "lon": p.lon} for p in qatar_grid(spec.step_deg)]
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO grid_point (grid, lat, lon, geom, on_land)
                SELECT :grid, c.lat, c.lon, c.geom, ST_Contains(b.geom, c.geom)
                FROM (SELECT CAST(:lat AS double precision) AS lat,
                             CAST(:lon AS double precision) AS lon,
                             ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) AS geom) c,
                     boundary b
                WHERE b.name = 'Qatar'
                  AND ST_DWithin(b.geom::geography, c.geom::geography, :buffer)
                ON CONFLICT (grid, lat, lon) DO NOTHING
                """
            ),
            [c | {"grid": spec.name, "buffer": spec.coastal_buffer_m} for c in candidates],
        )
        count = conn.execute(
            text("SELECT count(*) FROM grid_point WHERE grid = :g"), {"g": spec.name}
        ).scalar_one()
    return int(count)


def load_stations(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO station (id, name, geom)
                VALUES (:id, :name, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
                ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, geom = EXCLUDED.geom
                """
            ),
            [{"id": s, "name": n, "lat": la, "lon": lo} for s, n, la, lo in STATIONS],
        )


def setup(engine: Engine) -> dict[str, int]:
    load_boundary(engine)
    load_stations(engine)
    return {spec.name: build_grid(engine, spec) for spec in (WEATHER_GRID, AIR_QUALITY_GRID)}
