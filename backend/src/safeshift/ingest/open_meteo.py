"""Typed client for the Open-Meteo weather, archive and air-quality APIs.

Open-Meteo is free for non-commercial use: https://open-meteo.com/en/terms
"""

from __future__ import annotations

import time
from datetime import date, datetime
from typing import Any

import httpx
from pydantic import BaseModel, Field, model_validator

from safeshift.config import Settings, get_settings

# Variables needed to estimate outdoor WBGT (Liljegren model) for each grid point.
WEATHER_VARIABLES: tuple[str, ...] = (
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "shortwave_radiation",
    "direct_normal_irradiance",
    "diffuse_radiation",
    "surface_pressure",
)

AIR_QUALITY_VARIABLES: tuple[str, ...] = (
    "dust",
    "pm10",
    "pm2_5",
    "aerosol_optical_depth",
    "uv_index",
)


class OpenMeteoError(RuntimeError):
    """Raised when the API answers with an error payload or an unexpected shape."""


class HourlySeries(BaseModel):
    """Hourly values for one location. Missing hours are kept as None."""

    latitude: float
    longitude: float
    timezone: str
    units: dict[str, str]
    time: list[datetime]
    values: dict[str, list[float | None]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _lengths_match(self) -> HourlySeries:
        for name, series in self.values.items():
            if len(series) != len(self.time):
                raise ValueError(f"{name} has {len(series)} values for {len(self.time)} hours")
        return self

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> HourlySeries:
        if payload.get("error"):
            raise OpenMeteoError(str(payload.get("reason", "unknown error")))
        hourly = payload.get("hourly")
        if not isinstance(hourly, dict) or "time" not in hourly:
            raise OpenMeteoError("response has no hourly block")
        units = {k: v for k, v in payload.get("hourly_units", {}).items() if k != "time"}
        return cls(
            latitude=payload["latitude"],
            longitude=payload["longitude"],
            timezone=payload.get("timezone", "GMT"),
            units=units,
            time=hourly["time"],
            values={k: v for k, v in hourly.items() if k != "time"},
        )


class OpenMeteoClient:
    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.Client | None = None,
        timezone: str | None = None,
        max_retries: int = 4,
        backoff_seconds: float = 20.0,
    ):
        self.settings = settings or get_settings()
        self._client = client or httpx.Client(timeout=self.settings.http_timeout_seconds)
        # Ingestion stores UTC ("GMT"); the API can return local time for display use.
        self.timezone = timezone or self.settings.timezone
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.requests_made = 0

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> OpenMeteoClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _get(self, url: str, params: dict[str, Any]) -> list[HourlySeries]:
        response: httpx.Response | None = None
        for attempt in range(self.max_retries + 1):
            self.requests_made += 1
            try:
                response = self._client.get(url, params=params)
            except httpx.TransportError:
                # Timeouts and dropped connections are usually brief: retry them too.
                if attempt == self.max_retries:
                    raise
                time.sleep(self.backoff_seconds * (attempt + 1))
                continue
            # 429 = rate limited, 5xx = provider trouble: wait and retry.
            if response.status_code != 429 and response.status_code < 500:
                break
            if attempt < self.max_retries:
                time.sleep(self.backoff_seconds * (attempt + 1))
        assert response is not None
        try:
            payload = response.json()
        except ValueError as exc:
            raise OpenMeteoError(f"non-JSON response ({response.status_code})") from exc
        if response.status_code != 200:
            reason = payload.get("reason") if isinstance(payload, dict) else None
            raise OpenMeteoError(f"HTTP {response.status_code}: {reason}")
        # Several coordinates in one request return a list; one returns an object.
        items = payload if isinstance(payload, list) else [payload]
        return [HourlySeries.from_payload(item) for item in items]

    def _location_params(
        self, points: list[tuple[float, float]], variables: tuple[str, ...]
    ) -> dict[str, Any]:
        if not points:
            raise ValueError("at least one (lat, lon) point is required")
        return {
            "latitude": ",".join(f"{lat:.4f}" for lat, _ in points),
            "longitude": ",".join(f"{lon:.4f}" for _, lon in points),
            "hourly": ",".join(variables),
            "timezone": self.timezone,
            "wind_speed_unit": "ms",
        }

    def forecast(
        self,
        points: list[tuple[float, float]],
        days: int = 7,
        variables: tuple[str, ...] = WEATHER_VARIABLES,
    ) -> list[HourlySeries]:
        params = self._location_params(points, variables) | {"forecast_days": days}
        return self._get(self.settings.open_meteo_forecast_url, params)

    def archive(
        self,
        points: list[tuple[float, float]],
        start: date,
        end: date,
        variables: tuple[str, ...] = WEATHER_VARIABLES,
    ) -> list[HourlySeries]:
        if end < start:
            raise ValueError("end date is before start date")
        params = self._location_params(points, variables) | {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        return self._get(self.settings.open_meteo_archive_url, params)

    def historical_forecast(
        self,
        points: list[tuple[float, float]],
        start: date,
        end: date,
        variables: tuple[str, ...] = WEATHER_VARIABLES,
    ) -> list[HourlySeries]:
        """Archived short-range forecasts: what the model predicted for each hour."""
        if end < start:
            raise ValueError("end date is before start date")
        params = self._location_params(points, variables) | {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        return self._get(self.settings.open_meteo_historical_forecast_url, params)

    def air_quality(
        self,
        points: list[tuple[float, float]],
        days: int = 5,
        variables: tuple[str, ...] = AIR_QUALITY_VARIABLES,
        start: date | None = None,
        end: date | None = None,
    ) -> list[HourlySeries]:
        """Air-quality forecast, or history when start and end are given."""
        params = self._location_params(points, variables)
        if start and end:
            if end < start:
                raise ValueError("end date is before start date")
            params |= {"start_date": start.isoformat(), "end_date": end.isoformat()}
        else:
            params |= {"forecast_days": days}
        return self._get(self.settings.open_meteo_air_quality_url, params)
