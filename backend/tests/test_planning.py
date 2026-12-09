"""Site planner tests against a real PostGIS database with hand-written forecast rows.

The WBGT values here are test inputs chosen to exercise the rules, not real forecasts.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, text

from safeshift.ingest.grid_setup import setup
from safeshift.planning import format_plan, nearest_grid_point, plan_site
from safeshift.rules import QATAR_TZ, Status

DOHA = (25.2854, 51.5310)
# Midnight on 15 July 2026, Qatar time (21:00 UTC on the 14th).
DAY_START = datetime(2026, 7, 15, tzinfo=QATAR_TZ)


@pytest.fixture(scope="module")
def grid(engine: Engine) -> dict[str, int]:
    return setup(engine)


def _store_forecast(engine: Engine, point_id: int, wbgt_by_local_hour: dict[int, float | None]):
    issued = DAY_START.astimezone(UTC) - timedelta(hours=3)
    rows = [
        {
            "pid": point_id,
            "ts": (DAY_START + timedelta(hours=h)).astimezone(UTC),
            "issued": issued,
            "wbgt": w,
        }
        for h, w in wbgt_by_local_hour.items()
    ]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM weather_forecast"))
        conn.execute(
            text(
                "INSERT INTO weather_forecast (point_id, ts, issued_at, wbgt) "
                "VALUES (:pid, :ts, :issued, :wbgt)"
            ),
            rows,
        )


def test_nearest_grid_point_for_doha(engine: Engine, grid: dict[str, int]) -> None:
    g = nearest_grid_point(engine, *DOHA)
    assert g.distance_km < 8  # grid spacing is ~11 km, so the nearest is within ~8 km
    assert abs(g.lat - DOHA[0]) <= 0.05 and abs(g.lon - DOHA[1]) <= 0.05


def test_location_outside_qatar_is_rejected(engine: Engine, grid: dict[str, int]) -> None:
    with pytest.raises(ValueError, match="only covers Qatar"):
        nearest_grid_point(engine, 24.45, 54.37)  # Abu Dhabi


def test_summer_day_plan(clean_data: Engine, grid: dict[str, int]) -> None:
    point = nearest_grid_point(clean_data, *DOHA)
    # 05:00-19:00 local: cool early, banned midday, over the limit at 16:00, caution at
    # 17:00, safe again from 18:00; 08:00 has no data.
    wbgt = {h: 28.0 for h in range(5, 20)}
    wbgt.update({8: None, 12: 35.5, 16: 33.0, 17: 31.0})
    _store_forecast(clean_data, point.point_id, wbgt)

    plan = plan_site(clean_data, *DOHA, now=DAY_START)
    assert len(plan.days) == 1
    day = plan.days[0]
    assert len(day.hours) == 15
    # 10:00-15:00 banned (6 hours) + 16:00 over the limit = 7 stop hours.
    assert day.counts == {Status.SAFE: 6, Status.CAUTION: 2, Status.STOP: 7}
    assert day.peak == (DAY_START + timedelta(hours=12), 35.5)
    # Safe runs: 05-08 (3 h, broken by missing 08:00), 09-10 (1 h), 18-20 (2 h).
    assert day.best_window == (DAY_START + timedelta(hours=5), DAY_START + timedelta(hours=8))

    report = format_plan(plan)
    assert not plan.is_stale  # issued 3 hours before
    assert "WARNING" not in report
    assert "6 safe, 2 caution, 7 stop" in report
    assert "05h ...c.XXXXXXXc.." in report
    assert "longest safe window 05:00-08:00" in report


def test_past_hours_are_excluded(clean_data: Engine, grid: dict[str, int]) -> None:
    point = nearest_grid_point(clean_data, *DOHA)
    _store_forecast(clean_data, point.point_id, {h: 25.0 for h in range(0, 24)})
    plan = plan_site(clean_data, *DOHA, now=DAY_START + timedelta(hours=20, minutes=30))
    assert [d.hour_start.hour for d in plan.days[0].hours] == [20, 21, 22, 23]


def test_window_text_at_midnight() -> None:
    from safeshift.planning import format_window

    day = DAY_START.date()
    assert format_window(day, (DAY_START, DAY_START + timedelta(days=1))) == "all day"
    four = DAY_START + timedelta(hours=4)
    assert format_window(day, (four, DAY_START + timedelta(days=1))) == "04:00-24:00"
    assert format_window(day, (four, four + timedelta(hours=3))) == "04:00-07:00"


def test_old_forecast_is_flagged(clean_data: Engine, grid: dict[str, int]) -> None:
    point = nearest_grid_point(clean_data, *DOHA)
    _store_forecast(clean_data, point.point_id, {h: 25.0 for h in range(0, 24)})
    # The stored forecast was issued at 21:00 the evening before; a day later it is old.
    plan = plan_site(clean_data, *DOHA, now=DAY_START + timedelta(hours=22))
    assert plan.is_stale
    assert "more than 18 hours old" in format_plan(plan)
