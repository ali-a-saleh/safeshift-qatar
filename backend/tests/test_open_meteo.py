"""Client tests with mocked HTTP.

The payloads below are small hand-written fixtures in Open-Meteo's documented response
shape. They are test data, not real observations.
"""

from datetime import date

import httpx
import pytest
import respx

from safeshift.config import Settings
from safeshift.ingest.open_meteo import HourlySeries, OpenMeteoClient, OpenMeteoError

SETTINGS = Settings()


def _payload(lat: float, lon: float) -> dict[str, object]:
    return {
        "latitude": lat,
        "longitude": lon,
        "timezone": "Asia/Qatar",
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C"},
        "hourly": {
            "time": ["2026-07-15T12:00", "2026-07-15T13:00"],
            "temperature_2m": [41.0, None],
        },
    }


@respx.mock
def test_forecast_single_point() -> None:
    route = respx.get(SETTINGS.open_meteo_forecast_url).mock(
        return_value=httpx.Response(200, json=_payload(25.29, 51.53))
    )
    with OpenMeteoClient(SETTINGS) as client:
        [series] = client.forecast([(25.29, 51.53)], days=1, variables=("temperature_2m",))
    assert route.called
    params = route.calls.last.request.url.params
    assert params["latitude"] == "25.2900"
    assert params["timezone"] == "Asia/Qatar"
    assert series.values["temperature_2m"] == [41.0, None]
    assert series.units == {"temperature_2m": "°C"}


@respx.mock
def test_multiple_points_return_list() -> None:
    respx.get(SETTINGS.open_meteo_archive_url).mock(
        return_value=httpx.Response(200, json=[_payload(25.0, 51.0), _payload(25.5, 51.5)])
    )
    with OpenMeteoClient(SETTINGS) as client:
        result = client.archive([(25.0, 51.0), (25.5, 51.5)], date(2026, 7, 15), date(2026, 7, 15))
    assert [s.latitude for s in result] == [25.0, 25.5]


@respx.mock
def test_error_payload_raises() -> None:
    respx.get(SETTINGS.open_meteo_air_quality_url).mock(
        return_value=httpx.Response(400, json={"error": True, "reason": "bad variable"})
    )
    with OpenMeteoClient(SETTINGS) as client, pytest.raises(OpenMeteoError, match="bad variable"):
        client.air_quality([(25.29, 51.53)])


def test_archive_rejects_reversed_dates() -> None:
    with OpenMeteoClient(SETTINGS) as client, pytest.raises(ValueError):
        client.archive([(25.29, 51.53)], date(2026, 7, 2), date(2026, 7, 1))


def test_length_mismatch_rejected() -> None:
    bad = _payload(25.29, 51.53)
    bad["hourly"] = {"time": ["2026-07-15T12:00"], "temperature_2m": [1.0, 2.0]}
    with pytest.raises(ValueError):
        HourlySeries.from_payload(bad)


@respx.mock
def test_retries_network_errors_then_succeeds() -> None:
    route = respx.get(SETTINGS.open_meteo_archive_url).mock(
        side_effect=[
            httpx.ConnectTimeout("handshake timed out"),
            httpx.Response(429, json={"error": True, "reason": "rate limited"}),
            httpx.Response(200, json=_payload(25.29, 51.53)),
        ]
    )
    with OpenMeteoClient(SETTINGS, backoff_seconds=0) as client:
        [series] = client.archive([(25.29, 51.53)], date(2026, 7, 15), date(2026, 7, 15))
    assert route.call_count == 3
    assert client.requests_made == 3
    assert series.latitude == 25.29


@respx.mock
def test_gives_up_after_max_retries() -> None:
    respx.get(SETTINGS.open_meteo_archive_url).mock(side_effect=httpx.ConnectTimeout("down"))
    with (
        OpenMeteoClient(SETTINGS, backoff_seconds=0, max_retries=2) as client,
        pytest.raises(httpx.ConnectTimeout),
    ):
        client.archive([(25.29, 51.53)], date(2026, 7, 15), date(2026, 7, 15))
    assert client.requests_made == 3
