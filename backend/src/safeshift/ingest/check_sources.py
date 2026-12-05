"""Smoke-check every external data source with a real request for Doha.

Run:  python -m safeshift.ingest.check_sources
Prints what each source returned; exits non-zero if any source fails.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from datetime import date, timedelta

import httpx

from safeshift.ingest.open_meteo import HourlySeries, OpenMeteoClient, OpenMeteoError

DOHA = (25.29, 51.53)
METAR_URL = "https://aviationweather.gov/api/data/metar"
WAQI_URL = "https://api.waqi.info/feed/geo:25.29;51.53/"
OPEN_DATA_URL = "https://www.data.gov.qa/api/explore/v2.1/catalog/datasets"


def main() -> int:
    failures = 0
    with OpenMeteoClient() as om:
        checks: dict[str, Callable[[], list[HourlySeries]]] = {
            "forecast": lambda: om.forecast([DOHA], days=2),
            "archive": lambda: om.archive(
                [DOHA], date.today() - timedelta(days=30), date.today() - timedelta(days=29)
            ),
            "air_quality": lambda: om.air_quality([DOHA], days=2),
        }
        for name, call in checks.items():
            try:
                series = call()[0]
                sample = {k: v[12] for k, v in series.values.items()}
                print(f"[ok]   open-meteo {name}: {len(series.time)} hours, hour 12 = {sample}")
            except (OpenMeteoError, httpx.HTTPError) as exc:
                failures += 1
                print(f"[fail] open-meteo {name}: {exc}")

    with httpx.Client(timeout=30) as http:
        try:
            r = http.get(METAR_URL, params={"ids": "OTHH", "format": "json", "hours": 2})
            r.raise_for_status()
            obs = r.json()
            print(f"[ok]   METAR OTHH: {len(obs)} reports, latest: {obs[0]['rawOb']}")
        except (httpx.HTTPError, ValueError, IndexError, KeyError) as exc:
            failures += 1
            print(f"[fail] METAR OTHH: {exc}")

        try:
            r = http.get(OPEN_DATA_URL, params={"limit": 1})
            r.raise_for_status()
            print(f"[ok]   Qatar Open Data: {r.json()['total_count']} datasets")
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            failures += 1
            print(f"[fail] Qatar Open Data: {exc}")

        token = os.environ.get("SAFESHIFT_WAQI_TOKEN")
        if not token:
            print("[skip] WAQI: SAFESHIFT_WAQI_TOKEN not set")
        else:
            try:
                r = http.get(WAQI_URL, params={"token": token})
                r.raise_for_status()
                body = r.json()
                if body.get("status") != "ok":
                    raise ValueError(f"status {body.get('status')}: {body.get('data')}")
                station = body["data"]["city"]["name"]
                print(f"[ok]   WAQI: nearest station {station}, AQI {body['data']['aqi']}")
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                failures += 1
                # Never print the request URL: it contains the token.
                print(f"[fail] WAQI: {type(exc).__name__}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
