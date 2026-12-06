"""WBGT: hourly values for both weather datasets, and columns on the live forecast.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Same key as weather_hourly. Kept in its own table so the weather data stays
    # untouched and WBGT can be recomputed (e.g. after a model change) by itself.
    op.execute(
        """
        CREATE TABLE wbgt_hourly (
            dataset             smallint NOT NULL,
            point_id            integer NOT NULL,
            ts                  timestamptz NOT NULL,
            wbgt                real,
            globe               real,
            natural_wet_bulb    real,
            PRIMARY KEY (dataset, point_id, ts),
            FOREIGN KEY (dataset, point_id, ts)
                REFERENCES weather_hourly (dataset, point_id, ts) ON DELETE CASCADE
        )
        """
    )
    for column in ("wbgt", "globe", "natural_wet_bulb"):
        op.execute(f"ALTER TABLE weather_forecast ADD COLUMN {column} real")


def downgrade() -> None:
    for column in ("wbgt", "globe", "natural_wet_bulb"):
        op.execute(f"ALTER TABLE weather_forecast DROP COLUMN {column}")
    op.execute("DROP TABLE wbgt_hourly")
