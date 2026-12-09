"""SQLAlchemy Core table definitions matching the Alembic migrations.

Geometry columns are omitted here; they are written with explicit PostGIS SQL.
"""

from sqlalchemy import (
    REAL,
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    SmallInteger,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

WEATHER_COLUMNS = (
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "shortwave_radiation",
    "direct_normal_irradiance",
    "diffuse_radiation",
    "surface_pressure",
)
AIR_QUALITY_COLUMNS = ("dust", "pm10", "pm2_5", "aerosol_optical_depth", "uv_index")
WBGT_COLUMNS = ("wbgt", "globe", "natural_wet_bulb")

grid_point = Table(
    "grid_point",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("grid", Text, nullable=False),
    Column("lat", Float, nullable=False),
    Column("lon", Float, nullable=False),
    Column("on_land", Boolean, nullable=False),
)

ingestion_run = Table(
    "ingestion_run",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("job", Text, nullable=False),
    Column("params", JSONB, nullable=False),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    Column("status", Text, nullable=False),
    Column("requests", Integer, nullable=False),
    Column("rows_upserted", Integer, nullable=False),
    Column("rows_rejected", Integer, nullable=False),
    Column("error", Text),
)

weather_hourly = Table(
    "weather_hourly",
    metadata,
    Column("dataset", SmallInteger, primary_key=True),
    Column("point_id", Integer, primary_key=True),
    Column("ts", DateTime(timezone=True), primary_key=True),
    *(Column(c, REAL) for c in WEATHER_COLUMNS),
)

weather_forecast = Table(
    "weather_forecast",
    metadata,
    Column("point_id", Integer, primary_key=True),
    Column("ts", DateTime(timezone=True), primary_key=True),
    Column("issued_at", DateTime(timezone=True), nullable=False),
    *(Column(c, REAL) for c in WEATHER_COLUMNS),
    *(Column(c, REAL) for c in WBGT_COLUMNS),
    Column("wbgt_corrected", REAL),
)

wbgt_hourly = Table(
    "wbgt_hourly",
    metadata,
    Column("dataset", SmallInteger, primary_key=True),
    Column("point_id", Integer, primary_key=True),
    Column("ts", DateTime(timezone=True), primary_key=True),
    *(Column(c, REAL) for c in WBGT_COLUMNS),
)

air_quality_hourly = Table(
    "air_quality_hourly",
    metadata,
    Column("point_id", Integer, primary_key=True),
    Column("ts", DateTime(timezone=True), primary_key=True),
    Column("is_forecast", Boolean, nullable=False),
    *(Column(c, REAL) for c in AIR_QUALITY_COLUMNS),
)

station_obs = Table(
    "station_obs",
    metadata,
    Column("station_id", Text, primary_key=True),
    Column("ts", DateTime(timezone=True), primary_key=True),
    Column("temperature_c", REAL),
    Column("dewpoint_c", REAL),
    Column("wind_speed_kt", REAL),
)
