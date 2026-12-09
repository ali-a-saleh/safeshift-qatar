"""Database fixtures. Integration tests run against a real PostGIS database.

Set SAFESHIFT_TEST_DATABASE_URL (CI starts a postgis service); without it those tests skip.
The test database is wiped and migrated from scratch at the start of the session.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import Engine, text

from safeshift.db import make_engine, migrate
from safeshift.ingest.open_meteo import HourlySeries, OpenMeteoClient
from safeshift.ingest.validate import VALID_RANGES

TEST_DB_URL = os.environ.get("SAFESHIFT_TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    if not TEST_DB_URL:
        pytest.skip("SAFESHIFT_TEST_DATABASE_URL not set")
    eng = make_engine(TEST_DB_URL)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    migrate(TEST_DB_URL)
    yield eng
    eng.dispose()


@pytest.fixture
def clean_data(engine: Engine) -> Engine:
    """Empty the data tables (keeps boundary, stations and grid) before a test."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE weather_hourly, weather_forecast, air_quality_hourly, "
                "station_obs, ingestion_run, wbgt_hourly, site, app_user, model_run"
            )
        )
    return engine


class FakeOpenMeteo(OpenMeteoClient):
    """Returns generated test series instead of calling the API.

    The numbers are synthetic test data (a simple daily cycle), not real weather.
    """

    def __init__(self, bad_value_every: int = 0) -> None:
        self.requests_made = 0
        self.bad_value_every = bad_value_every
        self.calls: list[tuple[str, int, date | None, date | None]] = []

    def close(self) -> None:
        pass

    def _series(
        self, points: list[tuple[float, float]], start: date, end: date, variables: tuple[str, ...]
    ) -> list[HourlySeries]:
        self.requests_made += 1
        hours = [
            datetime.combine(start, datetime.min.time()) + timedelta(hours=h)
            for h in range(((end - start).days + 1) * 24)
        ]
        out = []
        for lat, lon in points:
            values: dict[str, list[float | None]] = {}
            for v in variables:
                low, high = VALID_RANGES[v]
                # Stay in the middle of the valid range, varying through the day.
                series: list[float | None] = [
                    low + (high - low) * (0.4 + 0.2 * (i % 24) / 24) for i in range(len(hours))
                ]
                if self.bad_value_every and v == "temperature_2m":
                    for i in range(0, len(series), self.bad_value_every):
                        series[i] = -999.0  # deliberately invalid
                values[v] = series
            out.append(
                HourlySeries(
                    latitude=lat,
                    longitude=lon,
                    timezone="GMT",
                    units={},
                    time=hours,
                    values=values,
                )
            )
        return out

    def archive(self, points, start, end, variables=()):  # type: ignore[no-untyped-def]
        self.calls.append(("archive", len(points), start, end))
        return self._series(points, start, end, variables)

    def historical_forecast(self, points, start, end, variables=()):  # type: ignore[no-untyped-def]
        self.calls.append(("historical_forecast", len(points), start, end))
        return self._series(points, start, end, variables)

    def forecast(self, points, days=7, variables=()):  # type: ignore[no-untyped-def]
        from safeshift.ingest.open_meteo import WEATHER_VARIABLES

        self.calls.append(("forecast", len(points), None, None))
        today = date.today()
        return self._series(
            points, today, today + timedelta(days=days - 1), variables or WEATHER_VARIABLES
        )

    def air_quality(self, points, days=5, variables=(), start=None, end=None):  # type: ignore[no-untyped-def]
        from safeshift.ingest.open_meteo import AIR_QUALITY_VARIABLES

        self.calls.append(("air_quality", len(points), start, end))
        if start is None or end is None:
            start = date.today()
            end = start + timedelta(days=days - 1)
        return self._series(points, start, end, variables or AIR_QUALITY_VARIABLES)
