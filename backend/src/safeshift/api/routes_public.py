"""Public endpoints: health, map, forecast and history. No account needed."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import text

from safeshift import __version__
from safeshift.api import schemas, services
from safeshift.api.deps import EngineDep

router = APIRouter()

MAX_HISTORY_DAYS = 366


def _outside_qatar(exc: ValueError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@router.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    """The process is up. Does not touch the database."""
    return {"status": "ok", "version": __version__}


@router.get("/health/ready", tags=["meta"])
def ready(engine: EngineDep) -> dict[str, str]:
    """The database is reachable and the grid is loaded."""
    try:
        with engine.connect() as conn:
            n = conn.execute(text("SELECT count(*) FROM grid_point")).scalar_one()
    except Exception as exc:  # noqa: BLE001  any database failure means not ready
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "database unavailable") from exc
    if not n:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "grid not loaded")
    return {"status": "ready"}


@router.get("/map/times", response_model=schemas.MapTimesOut, tags=["map"])
def map_times(engine: EngineDep) -> schemas.MapTimesOut:
    """Forecast hours available for the map, from now on."""
    return services.map_times(engine)


@router.get("/map/series", response_model=schemas.MapSeriesOut, tags=["map"])
def map_series(engine: EngineDep) -> schemas.MapSeriesOut:
    """Every forecast hour at every grid point in one compact response, for animation."""
    return services.map_series(engine)


@router.get("/map/wbgt", response_model=schemas.FeatureCollection, tags=["map"])
def map_wbgt(
    engine: EngineDep,
    time: Annotated[
        datetime | None,
        Query(
            description="Forecast hour with a time zone, e.g. 2026-12-10T13:00+03:00. "
            "Defaults to the first available hour."
        ),
    ] = None,
) -> schemas.FeatureCollection:
    """WBGT and safe / caution / stop at every grid point, as GeoJSON points."""
    if time is None:
        times = services.map_times(engine).times
        if not times:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no forecast loaded")
        time = times[0]
    elif time.tzinfo is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "time needs a time zone, e.g. +03:00"
        )
    fc = services.map_at(engine, time)
    if fc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no forecast for that hour")
    return fc


@router.get("/forecast", response_model=schemas.ForecastOut, tags=["forecast"])
def forecast(engine: EngineDep, lat: schemas.Lat, lon: schemas.Lon) -> schemas.ForecastOut:
    """Hourly forecast and decisions for any location in Qatar (nearest grid point)."""
    try:
        return services.forecast_for(engine, lat, lon)
    except ValueError as exc:
        raise _outside_qatar(exc) from exc


@router.get("/accuracy", response_model=schemas.AccuracyOut, tags=["accuracy"])
def accuracy(engine: EngineDep) -> schemas.AccuracyOut:
    """How the airport-calibrated correction did on its test period, and whether it is used."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT created_at, deployed, reason, report FROM model_run "
                "ORDER BY id DESC LIMIT 1"
            )
        ).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "the correction has not run yet")
    return schemas.AccuracyOut(**row._mapping)


@router.get("/history", response_model=schemas.HistoryOut, tags=["history"])
def history(
    engine: EngineDep, lat: schemas.Lat, lon: schemas.Lon, start: date, end: date
) -> schemas.HistoryOut:
    """Daily heat summary from past weather (reanalysis), up to a year at a time."""
    if end < start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "end is before start")
    if (end - start).days >= MAX_HISTORY_DAYS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "at most 366 days")
    try:
        return services.history_for(engine, lat, lon, start, end)
    except ValueError as exc:
        raise _outside_qatar(exc) from exc
