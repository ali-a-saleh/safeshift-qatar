"""Integration tests for the schema, grid setup and ingestion jobs (real PostGIS)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine, text

from safeshift.ingest.grid_setup import setup
from safeshift.ingest.pipeline import (
    Dataset,
    backfill_air_quality,
    backfill_weather,
    month_chunks,
    refresh_forecasts,
)
from tests.conftest import FakeOpenMeteo


def scalar(engine: Engine, sql: str, **params: object) -> object:
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar_one()


@pytest.fixture(scope="module")
def grid(engine: Engine) -> dict[str, int]:
    return setup(engine)


def test_month_chunks_split_on_calendar_months() -> None:
    assert month_chunks(date(2026, 1, 20), date(2026, 3, 5)) == [
        (date(2026, 1, 20), date(2026, 1, 31)),
        (date(2026, 2, 1), date(2026, 2, 28)),
        (date(2026, 3, 1), date(2026, 3, 5)),
    ]


def test_grid_keeps_land_and_coast_only(engine: Engine, grid: dict[str, int]) -> None:
    # Deterministic: grid spacing, the boundary file and the coastal buffers fix these.
    assert grid == {"wx_0.10": 131, "aq_0.25": 32}
    # Central Doha (25.3 N, 51.5 E) is on land.
    assert scalar(
        engine, "SELECT on_land FROM grid_point WHERE grid='wx_0.10' AND lat=25.3 AND lon=51.5"
    )
    # Open sea north-west of the peninsula is excluded.
    assert (
        scalar(
            engine,
            "SELECT count(*) FROM grid_point WHERE grid='wx_0.10' AND lat=26.2 AND lon=50.7",
        )
        == 0
    )
    assert scalar(engine, "SELECT count(*) FROM station") == 2


def test_setup_is_idempotent(engine: Engine, grid: dict[str, int]) -> None:
    assert setup(engine) == grid


def test_weather_backfill_loads_validates_and_resumes(
    clean_data: Engine, grid: dict[str, int]
) -> None:
    client = FakeOpenMeteo(bad_value_every=100)
    stats = backfill_weather(
        clean_data, client, Dataset.REANALYSIS, date(2026, 7, 30), date(2026, 8, 2),
        batch_size=50, pause_seconds=0, log=lambda _: None,
    )  # fmt: skip
    hours = 4 * 24
    assert stats.rows_upserted == grid["wx_0.10"] * hours
    assert stats.validation.rejected > 0
    assert (
        scalar(clean_data, "SELECT count(*) FROM weather_hourly WHERE dataset=1")
        == grid["wx_0.10"] * hours
    )
    # Invalid values are stored as NULL, never as -999.
    assert scalar(clean_data, "SELECT min(temperature_2m) FROM weather_hourly") > -10
    assert (
        scalar(clean_data, "SELECT count(*) FROM weather_hourly WHERE temperature_2m IS NULL") > 0
    )
    # Timestamps are stored in UTC.
    assert scalar(clean_data, "SELECT min(ts) FROM weather_hourly") == datetime(
        2026, 7, 30, tzinfo=UTC
    )
    run = scalar(clean_data, "SELECT status FROM ingestion_run ORDER BY id DESC LIMIT 1")
    assert run == "success"

    # A second run finds every chunk complete and makes no requests.
    again = FakeOpenMeteo()
    stats2 = backfill_weather(
        clean_data, again, Dataset.REANALYSIS, date(2026, 7, 30), date(2026, 8, 2),
        batch_size=50, pause_seconds=0, log=lambda _: None,
    )  # fmt: skip
    assert again.requests_made == 0
    assert stats2.chunks_skipped == 3 * 2  # 3 batches x 2 months


def test_datasets_are_kept_separate(clean_data: Engine, grid: dict[str, int]) -> None:
    for ds in (Dataset.REANALYSIS, Dataset.HISTORICAL_FORECAST):
        backfill_weather(
            clean_data, FakeOpenMeteo(), ds, date(2026, 7, 1), date(2026, 7, 1),
            batch_size=200, pause_seconds=0, log=lambda _: None,
        )  # fmt: skip
    assert scalar(clean_data, "SELECT count(DISTINCT dataset) FROM weather_hourly") == 2


def test_air_quality_history_and_forecast(clean_data: Engine, grid: dict[str, int]) -> None:
    backfill_air_quality(
        clean_data, FakeOpenMeteo(), date(2026, 7, 1), date(2026, 7, 2),
        pause_seconds=0, log=lambda _: None,
    )  # fmt: skip
    assert scalar(clean_data, "SELECT count(*) FROM air_quality_hourly") == grid["aq_0.25"] * 48

    stats = refresh_forecasts(clean_data, FakeOpenMeteo(), pause_seconds=0, log=lambda _: None)
    assert scalar(clean_data, "SELECT count(*) FROM weather_forecast") == grid["wx_0.10"] * 7 * 24
    assert scalar(clean_data, "SELECT count(*) FROM air_quality_hourly WHERE is_forecast") == (
        grid["aq_0.25"] * 5 * 24
    )
    assert stats.rows_upserted == grid["wx_0.10"] * 7 * 24 + grid["aq_0.25"] * 5 * 24

    # Refreshing again replaces the weather forecast rather than adding to it.
    refresh_forecasts(clean_data, FakeOpenMeteo(), pause_seconds=0, log=lambda _: None)
    assert scalar(clean_data, "SELECT count(*) FROM weather_forecast") == grid["wx_0.10"] * 7 * 24


def test_failed_run_is_recorded(clean_data: Engine, grid: dict[str, int]) -> None:
    class Broken(FakeOpenMeteo):
        def archive(self, points, start, end, variables=()):  # type: ignore[no-untyped-def]
            raise ConnectionError("provider down")

    with pytest.raises(ConnectionError):
        backfill_weather(
            clean_data, Broken(), Dataset.REANALYSIS, date(2026, 7, 1), date(2026, 7, 1),
            pause_seconds=0, log=lambda _: None,
        )  # fmt: skip
    status, error = None, None
    with clean_data.connect() as conn:
        status, error = conn.execute(
            text("SELECT status, error FROM ingestion_run ORDER BY id DESC LIMIT 1")
        ).one()
    assert status == "failed"
    assert "provider down" in error


def test_compute_wbgt_from_stored_weather(clean_data: Engine, grid: dict[str, int]) -> None:
    from safeshift.ingest.wbgt_job import compute_wbgt

    backfill_weather(
        clean_data, FakeOpenMeteo(), Dataset.REANALYSIS, date(2026, 7, 15), date(2026, 7, 15),
        batch_size=200, pause_seconds=0, log=lambda _: None,
    )  # fmt: skip
    stats = compute_wbgt(
        clean_data, Dataset.REANALYSIS, date(2026, 7, 15), date(2026, 7, 15), log=lambda _: None
    )
    n = grid["wx_0.10"] * 24
    assert stats.rows_upserted == n
    assert scalar(clean_data, "SELECT count(*) FROM wbgt_hourly WHERE wbgt IS NOT NULL") == n
    # Running it again updates rather than duplicates.
    compute_wbgt(
        clean_data, Dataset.REANALYSIS, date(2026, 7, 15), date(2026, 7, 15), log=lambda _: None
    )
    assert scalar(clean_data, "SELECT count(*) FROM wbgt_hourly") == n


def test_forecast_refresh_includes_wbgt(clean_data: Engine, grid: dict[str, int]) -> None:
    refresh_forecasts(clean_data, FakeOpenMeteo(), pause_seconds=0, log=lambda _: None)
    assert scalar(clean_data, "SELECT count(*) FROM weather_forecast WHERE wbgt IS NULL") == 0
