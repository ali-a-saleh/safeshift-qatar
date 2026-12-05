"""Initial schema: grid, boundary, ingestion runs, weather, air quality, observations.

Revision ID: 0001
Revises:
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    # Country boundary used to keep grid points on land (plus a coastal buffer).
    op.execute(
        """
        CREATE TABLE boundary (
            id          serial PRIMARY KEY,
            name        text NOT NULL UNIQUE,
            source      text NOT NULL,
            license     text NOT NULL,
            geom        geometry(MultiPolygon, 4326) NOT NULL
        )
        """
    )

    # Points we fetch data for. 'wx_0.10' = weather grid, 'aq_0.25' = air-quality grid.
    op.execute(
        """
        CREATE TABLE grid_point (
            id          serial PRIMARY KEY,
            grid        text NOT NULL,
            lat         double precision NOT NULL,
            lon         double precision NOT NULL,
            geom        geometry(Point, 4326) NOT NULL,
            on_land     boolean NOT NULL,
            UNIQUE (grid, lat, lon)
        )
        """
    )
    op.execute("CREATE INDEX grid_point_geom_idx ON grid_point USING gist (geom)")

    # One row per ingestion job, for auditing what was loaded, when, and how it went.
    op.execute(
        """
        CREATE TABLE ingestion_run (
            id              bigserial PRIMARY KEY,
            job             text NOT NULL,
            params          jsonb NOT NULL DEFAULT '{}',
            started_at      timestamptz NOT NULL DEFAULT now(),
            finished_at     timestamptz,
            status          text NOT NULL DEFAULT 'running'
                            CHECK (status IN ('running', 'success', 'partial', 'failed')),
            requests        integer NOT NULL DEFAULT 0,
            rows_upserted   integer NOT NULL DEFAULT 0,
            rows_rejected   integer NOT NULL DEFAULT 0,
            error           text
        )
        """
    )

    # Hourly weather. dataset 1 = reanalysis (ERA5 family, best estimate of what happened),
    # dataset 2 = historical forecast (what the model predicted, used to learn its errors).
    # real (4 bytes) keeps a year of the full grid inside a free-tier database.
    op.execute(
        """
        CREATE TABLE weather_hourly (
            dataset                  smallint NOT NULL CHECK (dataset IN (1, 2)),
            point_id                 integer NOT NULL REFERENCES grid_point(id),
            ts                       timestamptz NOT NULL,
            temperature_2m           real,
            relative_humidity_2m     real,
            wind_speed_10m           real,
            shortwave_radiation      real,
            direct_normal_irradiance real,
            diffuse_radiation        real,
            surface_pressure         real,
            PRIMARY KEY (dataset, point_id, ts)
        )
        """
    )

    # Latest live forecast only; replaced on every run.
    op.execute(
        """
        CREATE TABLE weather_forecast (
            point_id                 integer NOT NULL REFERENCES grid_point(id),
            ts                       timestamptz NOT NULL,
            issued_at                timestamptz NOT NULL,
            temperature_2m           real,
            relative_humidity_2m     real,
            wind_speed_10m           real,
            shortwave_radiation      real,
            direct_normal_irradiance real,
            diffuse_radiation        real,
            surface_pressure         real,
            PRIMARY KEY (point_id, ts)
        )
        """
    )

    op.execute(
        """
        CREATE TABLE air_quality_hourly (
            point_id                integer NOT NULL REFERENCES grid_point(id),
            ts                      timestamptz NOT NULL,
            is_forecast             boolean NOT NULL DEFAULT false,
            dust                    real,
            pm10                    real,
            pm2_5                   real,
            aerosol_optical_depth   real,
            uv_index                real,
            PRIMARY KEY (point_id, ts)
        )
        """
    )

    # Weather stations with real measurements (ground truth for accuracy).
    op.execute(
        """
        CREATE TABLE station (
            id      text PRIMARY KEY,
            name    text NOT NULL,
            geom    geometry(Point, 4326) NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE station_obs (
            station_id      text NOT NULL REFERENCES station(id),
            ts              timestamptz NOT NULL,
            temperature_c   real,
            dewpoint_c      real,
            wind_speed_kt   real,
            PRIMARY KEY (station_id, ts)
        )
        """
    )


def downgrade() -> None:
    for table in (
        "station_obs",
        "station",
        "air_quality_hourly",
        "weather_forecast",
        "weather_hourly",
        "ingestion_run",
        "grid_point",
        "boundary",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table}")
