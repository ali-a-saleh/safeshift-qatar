"""Calendar feed tests. Forecast values are hand-written test inputs, not real weather."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from safeshift.api.schemas import ForecastOut, GridPointOut, HourOut
from safeshift.calendar import build_feed, escape, fold, periods
from safeshift.rules import QATAR_TZ
from tests.test_api_routes import DOHA, client, grid, register_and_login, store_forecast  # noqa: F401

T0 = datetime(2026, 7, 15, 8, tzinfo=QATAR_TZ)


def hour(i: int, status: str, wbgt: float, reasons: list[str] | None = None) -> HourOut:
    return HourOut(
        time=T0 + timedelta(hours=i), status=status, reasons=reasons or [], wbgt=wbgt,
        temperature=None, humidity=None, wind=None, solar=None, dust=None,
    )  # fmt: skip


def forecast(hours: list[HourOut]) -> ForecastOut:
    return ForecastOut(
        grid_point=GridPointOut(id=1, lat=25.3, lon=51.5, distance_km=2.0),
        issued_at=T0 - timedelta(hours=3), stale=False, days=[], hours=hours,
    )  # fmt: skip


def unfold(ics: str) -> list[str]:
    return ics.replace("\r\n ", "").split("\r\n")


def test_escape_and_fold() -> None:
    assert escape("a,b;c\\d\ne") == r"a\,b\;c\\d\ne"
    long = "SUMMARY:" + "موقع لوسيل، " * 20
    folded = fold(long)
    assert all(len(part.encode()) <= 75 for part in folded.split("\r\n"))
    assert folded.replace("\r\n ", "") == long  # nothing lost or split mid-letter


def test_periods_group_consecutive_hours_by_status() -> None:
    hours = [hour(0, "safe", 28), hour(1, "caution", 31), hour(2, "stop", 33), hour(3, "stop", 34),
             hour(4, "caution", 31), hour(5, "safe", 29), hour(7, "stop", 33)]  # fmt: skip
    got = [(s, len(run)) for s, run in periods(hours)]
    assert got == [("caution", 1), ("stop", 2), ("caution", 1), ("stop", 1)]


def test_feed_has_one_event_per_period_and_reminds_before_stops() -> None:
    hours = [hour(0, "safe", 28), hour(1, "caution", 31.2, ["wbgt_near_limit"]),
             hour(2, "stop", 33.4, ["summer_midday_ban", "wbgt_over_limit"]),
             hour(3, "stop", 32.6, ["summer_midday_ban", "wbgt_over_limit"])]  # fmt: skip
    ics = build_feed(site_name="Lusail tower, block A", lat=25.42, lon=51.49,
                     forecast=forecast(hours), token="a" * 64, site_url="https://example.org",
                     now=T0)  # fmt: skip
    assert ics.endswith("\r\n") and "\n" not in ics.replace("\r\n", "")
    lines = unfold(ics)
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-2] == "END:VCALENDAR"
    assert lines.count("BEGIN:VEVENT") == 2 and lines.count("BEGIN:VALARM") == 1
    assert "SUMMARY:Heat caution: Lusail tower\\, block A" in lines
    assert "SUMMARY:Stop outdoor work: Lusail tower\\, block A" in lines
    # 10:00-12:00 Qatar time is 07:00-09:00 UTC.
    assert "DTSTART:20260715T070000Z" in lines and "DTEND:20260715T090000Z" in lines
    assert "UID:aaaaaaaaaaaa-20260715T07-stop@safeshift-qatar" in lines
    desc = next(x for x in lines if x.startswith("DESCRIPTION:Outdoor work must stop"))
    assert "Peak WBGT 33.4 °C" in desc and "summer midday ban" in desc
    assert "https://example.org/plan?lat=25.42" in desc


def test_feed_parses_with_a_standard_calendar_library() -> None:
    from icalendar import Calendar

    hours = [
        hour(i, "stop" if 2 <= i <= 4 else "caution", 33 if 2 <= i <= 4 else 31) for i in range(6)
    ]
    ics = build_feed(site_name="الوكرة، موقع ١", lat=25.17, lon=51.60, forecast=forecast(hours),
                     token="c" * 64, site_url="https://example.org", now=T0)  # fmt: skip
    cal = Calendar.from_ical(ics)
    events = list(cal.walk("VEVENT"))
    assert [str(e["SUMMARY"]).split(":")[0] for e in events] == [
        "Heat caution",
        "Stop outdoor work",
        "Heat caution",
    ]
    assert str(events[1]["SUMMARY"]).endswith("الوكرة، موقع ١")  # Arabic survives folding
    assert events[1].decoded("DTEND") - events[1].decoded("DTSTART") == timedelta(hours=3)
    assert len(list(cal.walk("VALARM"))) == 1


def test_no_warnings_gives_an_empty_valid_calendar() -> None:
    quiet = forecast([hour(0, "safe", 20)])
    ics = build_feed(site_name="Dukhan", lat=25.43, lon=50.79, forecast=quiet,
                     token="b" * 64, site_url="", now=T0)  # fmt: skip
    assert "BEGIN:VEVENT" not in ics and ics.startswith("BEGIN:VCALENDAR")


# ----------------------------------------------------------------------------- API


def test_calendar_feed_endpoint(client: TestClient, clean_data: Engine) -> None:  # noqa: F811
    store_forecast(clean_data, [25.0, 31.0, 33.0, 33.5])
    h = register_and_login(client)
    site = client.post("/sites", headers=h, json={"name": "Lusail tower", **DOHA}).json()
    token = site["calendar_token"]
    assert re.fullmatch(r"[0-9a-f]{64}", token)

    r = client.get(f"/calendar/{token}.ics")  # no login needed
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    assert "X-WR-CALNAME:SafeShift: Lusail tower" in unfold(r.text)
    assert unfold(r.text).count("BEGIN:VEVENT") >= 1

    assert client.get("/calendar/" + "0" * 64 + ".ics").status_code == 404
    assert client.get("/calendar/not-a-token.ics").status_code == 404


def test_reset_replaces_the_link(client: TestClient) -> None:  # noqa: F811
    alice = register_and_login(client, "alice@example.com")
    bob = register_and_login(client, "bob@example.com")
    site = client.post("/sites", headers=alice, json={"name": "Mesaieed", **DOHA}).json()
    old = site["calendar_token"]
    assert client.post(f"/sites/{site['id']}/calendar/reset", headers=bob).status_code == 404
    new = client.post(f"/sites/{site['id']}/calendar/reset", headers=alice).json()["calendar_token"]
    assert new != old
    assert client.get(f"/calendar/{old}.ics").status_code == 404
    assert client.get(f"/calendar/{new}.ics").status_code == 200
