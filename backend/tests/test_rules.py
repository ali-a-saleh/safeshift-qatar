"""Specification for the work-rules engine (safeshift/rules.py).

These tests are skipped until the engine is implemented, so CI stays green meanwhile.
"""

from datetime import UTC, datetime, timedelta

import pytest

from safeshift.rules import (
    QATAR_TZ,
    Decision,
    Reason,
    Status,
    assess_hour,
    longest_safe_window,
)

try:
    assess_hour(datetime(2026, 1, 1, 8, tzinfo=QATAR_TZ), 20.0)
except NotImplementedError:
    pytest.skip("rules engine not implemented yet (exercise)", allow_module_level=True)


def q(month: int, day: int, hour: int, minute: int = 0) -> datetime:
    """A time in Qatar, 2026."""
    return datetime(2026, month, day, hour, minute, tzinfo=QATAR_TZ)


# ------------------------------------------------------------------ WBGT only (winter)


def test_cool_hour_is_safe() -> None:
    d = assess_hour(q(1, 15, 9), 20.0)
    assert d.status is Status.SAFE
    assert d.reasons == []


def test_above_limit_is_stop() -> None:
    d = assess_hour(q(1, 15, 9), 32.2)
    assert d.status is Status.STOP
    assert d.reasons == [Reason.WBGT_OVER_LIMIT]


def test_exactly_at_limit_is_caution_not_stop() -> None:
    # The law says "above 32.1", so 32.1 itself is not a stop.
    d = assess_hour(q(1, 15, 9), 32.1)
    assert d.status is Status.CAUTION
    assert d.reasons == [Reason.WBGT_NEAR_LIMIT]


@pytest.mark.parametrize("wbgt", [30.1, 31.0, 32.0])
def test_caution_band(wbgt: float) -> None:
    assert assess_hour(q(1, 15, 9), wbgt).status is Status.CAUTION


def test_just_below_caution_band_is_safe() -> None:
    assert assess_hour(q(1, 15, 9), 30.09).status is Status.SAFE


def test_missing_wbgt_is_caution() -> None:
    d = assess_hour(q(1, 15, 9), None)
    assert d.status is Status.CAUTION
    assert d.reasons == [Reason.WBGT_MISSING]


# ------------------------------------------------------------------ summer midday ban


@pytest.mark.parametrize("hour", [10, 11, 12, 13, 14, 15])
def test_midday_hours_are_banned_in_summer(hour: int) -> None:
    d = assess_hour(q(7, 15, hour), 25.0)
    assert d.status is Status.STOP
    assert d.reasons == [Reason.SUMMER_MIDDAY_BAN]


@pytest.mark.parametrize("hour", [5, 9, 16, 20])
def test_hours_outside_the_window_are_not_banned(hour: int) -> None:
    assert assess_hour(q(7, 15, hour), 25.0).status is Status.SAFE


def test_ban_covers_first_and_last_day() -> None:
    assert assess_hour(q(6, 1, 12), 25.0).status is Status.STOP
    assert assess_hour(q(9, 15, 12), 25.0).status is Status.STOP


def test_no_ban_just_outside_the_season() -> None:
    assert assess_hour(q(5, 31, 12), 25.0).status is Status.SAFE
    assert assess_hour(q(9, 16, 12), 25.0).status is Status.SAFE


def test_both_reasons_listed_in_order() -> None:
    d = assess_hour(q(8, 10, 12), 36.0)
    assert d.status is Status.STOP
    assert d.reasons == [Reason.SUMMER_MIDDAY_BAN, Reason.WBGT_OVER_LIMIT]


def test_ban_with_near_limit_wbgt_is_still_stop() -> None:
    d = assess_hour(q(8, 10, 11), 31.0)
    assert d.status is Status.STOP
    assert d.reasons == [Reason.SUMMER_MIDDAY_BAN, Reason.WBGT_NEAR_LIMIT]


# ------------------------------------------------------------------ time zones


def test_utc_input_is_converted_to_qatar_time() -> None:
    # 07:00 UTC is 10:00 in Qatar (UTC+3): banned in summer.
    d = assess_hour(datetime(2026, 7, 15, 7, tzinfo=UTC), 25.0)
    assert d.status is Status.STOP
    assert d.hour_start == q(7, 15, 10)
    assert d.hour_start.utcoffset() == timedelta(hours=3)


def test_late_utc_hour_falls_on_the_next_qatar_day() -> None:
    # 22:00 UTC on 31 May is 01:00 on 1 June in Qatar.
    d = assess_hour(datetime(2026, 5, 31, 22, tzinfo=UTC), 25.0)
    assert d.hour_start == q(6, 1, 1)
    assert d.status is Status.SAFE


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(ValueError):
        assess_hour(datetime(2026, 7, 15, 12), 25.0)


# ------------------------------------------------------------------ longest safe window


def day(wbgts: list[float | None], start_hour: int = 5) -> list[Decision]:
    return [assess_hour(q(1, 15, start_hour + i), w) for i, w in enumerate(wbgts)]


def test_longest_window_found() -> None:
    #            5     6     7     8     9    10    11    12
    decisions = day([20.0, 21.0, 31.0, 20.0, 21.0, 22.0, 33.0, 20.0])
    assert longest_safe_window(decisions) == (q(1, 15, 8), q(1, 15, 11))


def test_tie_goes_to_the_earlier_window() -> None:
    decisions = day([20.0, 20.0, 33.0, 20.0, 20.0])
    assert longest_safe_window(decisions) == (q(1, 15, 5), q(1, 15, 7))


def test_whole_day_safe() -> None:
    decisions = day([20.0] * 4)
    assert longest_safe_window(decisions) == (q(1, 15, 5), q(1, 15, 9))


def test_no_safe_hour_returns_none() -> None:
    assert longest_safe_window(day([33.0, None, 31.0])) is None
    assert longest_safe_window([]) is None


def test_gap_in_hours_breaks_the_window() -> None:
    decisions = [
        assess_hour(q(1, 15, 5), 20.0),
        assess_hour(q(1, 15, 6), 20.0),
        assess_hour(q(1, 15, 8), 20.0),  # 07:00 missing
    ]
    assert longest_safe_window(decisions) == (q(1, 15, 5), q(1, 15, 7))


def test_summer_ban_splits_the_day() -> None:
    hours = [assess_hour(q(7, 15, h), 28.0) for h in range(5, 20)]
    # 05:00-10:00 is 5 hours; 16:00-20:00 is 4 hours.
    assert longest_safe_window(hours) == (q(7, 15, 5), q(7, 15, 10))
