"""Request and response models (they also generate the OpenAPI docs at /docs)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from safeshift.ingest.grid import QATAR_BBOX

SOUTH, WEST, NORTH, EAST = QATAR_BBOX
Lat = Annotated[float, Field(ge=SOUTH - 0.2, le=NORTH + 0.2, description="Latitude, °N")]
Lon = Annotated[float, Field(ge=WEST - 0.2, le=EAST + 0.2, description="Longitude, °E")]
StatusName = Literal["safe", "caution", "stop"]


# ----------------------------------------------------------------------------- forecast


class GridPointOut(BaseModel):
    id: int
    lat: float
    lon: float
    distance_km: float


class HourOut(BaseModel):
    time: datetime = Field(description="Start of the hour, Qatar time")
    status: StatusName
    reasons: list[str]
    wbgt: float | None = Field(
        description="Outdoor WBGT used for the status, °C: the higher of the raw and the "
        "airport-calibrated forecast"
    )
    wbgt_forecast: float | None = Field(None, description="WBGT from the raw forecast, °C")
    wbgt_corrected: float | None = Field(
        None, description="WBGT after the airport-calibrated correction, °C (null when not in use)"
    )
    temperature: float | None = Field(description="Air temperature at 2 m, °C")
    humidity: float | None = Field(description="Relative humidity, %")
    wind: float | None = Field(description="Wind speed at 10 m, m/s")
    solar: float | None = Field(description="Shortwave radiation, W/m²")
    dust: float | None = Field(description="Dust concentration, µg/m³")


class WindowOut(BaseModel):
    start: datetime
    end: datetime


class DayOut(BaseModel):
    date: date
    safe_hours: int
    caution_hours: int
    stop_hours: int
    peak_wbgt: float | None
    peak_time: datetime | None
    longest_safe_window: WindowOut | None


class ForecastOut(BaseModel):
    grid_point: GridPointOut
    issued_at: datetime | None
    stale: bool = Field(description="True if the forecast is more than 18 hours old")
    days: list[DayOut]
    hours: list[HourOut]


# ----------------------------------------------------------------------------- map


class MapTimesOut(BaseModel):
    issued_at: datetime | None
    times: list[datetime]


class SeriesPointOut(BaseModel):
    id: int
    lat: float
    lon: float


class MapSeriesOut(BaseModel):
    """Every forecast hour at every grid point, compact enough to animate in the browser.

    wbgt[h][p] and status[h][p] belong to times[h] and points[p]. Status codes:
    0 safe, 1 caution, 2 stop.
    """

    issued_at: datetime | None
    points: list[SeriesPointOut]
    times: list[datetime]
    wbgt: list[list[float | None]]
    status: list[list[int]]
    ban: list[bool] = Field(description="Hour falls inside the summer midday ban")


class FeatureCollection(BaseModel):
    """GeoJSON (RFC 7946); coordinates are [longitude, latitude]."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    time: datetime
    features: list[dict[str, Any]]


# ----------------------------------------------------------------------------- history


class HistoryDayOut(BaseModel):
    date: date
    max_wbgt: float | None
    max_temperature: float | None
    hours_over_limit: int = Field(description="Hours with WBGT above 32.1 °C")
    hours_banned: int = Field(description="Hours inside the summer midday ban")


class HistoryOut(BaseModel):
    grid_point: GridPointOut
    source: Literal["reanalysis"] = "reanalysis"
    days: list[HistoryDayOut]


# ----------------------------------------------------------------------------- accounts


Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]


class RegisterIn(BaseModel):
    email: EmailStr
    password: Password


class LoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(max_length=128)]


class UserOut(BaseModel):
    id: int
    email: str


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until the token expires")


# ----------------------------------------------------------------------------- sites


SiteName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class SiteIn(BaseModel):
    name: SiteName
    lat: Lat
    lon: Lon


class SiteOut(BaseModel):
    id: int
    name: str
    lat: float
    lon: float
    created_at: datetime
    calendar_token: str = Field(
        description="Secret code for this site's calendar feed, GET /calendar/{code}.ics. "
        "Anyone with it can read the site's warnings; reset it with POST "
        "/sites/{id}/calendar/reset."
    )


class AccuracyOut(BaseModel):
    """The latest forecast-correction run: whether it is in use and its test-period results."""

    created_at: datetime
    deployed: bool
    reason: str
    report: dict[str, Any] = Field(
        description="Training and test periods, and errors for each variant on the test period"
    )


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AssistantIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)


class AssistantOut(BaseModel):
    answer: str
    sources: list[str] = Field(description="SafeShift data the answer was based on")
