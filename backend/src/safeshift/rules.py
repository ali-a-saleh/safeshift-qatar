"""Work-rules engine: turns a WBGT value and a time into SAFE, CAUTION or STOP.

The rules (Qatar, Ministerial Decision No. 17 of 2021, plus one SafeShift addition):

1. Summer midday ban (Article 2): from 1 June to 15 September, outdoor work is not
   allowed from 10:00 to 15:30 Qatar time. An hour is banned if any part of it falls in
   that window, so the hours starting at 10:00, 11:00, 12:00, 13:00, 14:00 and 15:00 are
   banned; the hour starting at 09:00 is not. Both 1 June and 15 September are included.
2. WBGT limit (all year): work must stop when WBGT is above 32.1 °C (strictly greater).
3. SafeShift caution band (our own rule, not the law): WBGT from 30.1 °C up to and
   including 32.1 °C is CAUTION, because forecasts have errors of about 1-2 °C.
4. Missing data: if WBGT is None, the heat is unknown, so the hour is CAUTION.

Several reasons can apply to one hour; the status is the most serious one
(STOP > CAUTION > SAFE) and every reason that applies is listed.

Times: hour_start must be timezone-aware (any zone). Convert it to Qatar time
(QATAR_TZ) before applying the rules. A naive datetime (no tzinfo) is a ValueError.

The full specification is tests/test_rules.py; docs/rules.md walks through this code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from enum import IntEnum
from zoneinfo import ZoneInfo

QATAR_TZ = ZoneInfo("Asia/Qatar")
WBGT_LIMIT_C = 32.1
CAUTION_FROM_C = 30.1

# Summer midday ban window (Article 2). Season dates are (month, day) pairs so they can
# be compared as tuples: (6, 1) <= (7, 15) <= (9, 15) is True.
BAN_SEASON_START = (6, 1)
BAN_SEASON_END = (9, 15)
BAN_FROM = time(10, 0)
BAN_UNTIL = time(15, 30)
ONE_HOUR = timedelta(hours=1)


class Status(IntEnum):
    """Ordered so that max() gives the most serious status."""

    SAFE = 0
    CAUTION = 1
    STOP = 2


class Reason:
    SUMMER_MIDDAY_BAN = "summer_midday_ban"
    WBGT_OVER_LIMIT = "wbgt_over_limit"
    WBGT_NEAR_LIMIT = "wbgt_near_limit"
    WBGT_MISSING = "wbgt_missing"


@dataclass(frozen=True)
class Decision:
    hour_start: datetime  # in Qatar time
    status: Status
    reasons: list[str] = field(default_factory=list)


def assess_hour(hour_start: datetime, wbgt_c: float | None) -> Decision:
    """Decide SAFE / CAUTION / STOP for the one-hour period starting at hour_start.

    Returns a Decision whose hour_start is converted to Qatar time and whose reasons
    list every rule that applies, in this order: summer_midday_ban, wbgt_over_limit,
    wbgt_near_limit, wbgt_missing. A SAFE hour has an empty reasons list.
    """
    # 1. Refuse naive datetimes: without a time zone we can't know the Qatar hour, and
    #    guessing wrong would shift the midday ban by hours.
    if hour_start.tzinfo is None or hour_start.utcoffset() is None:
        raise ValueError("hour_start must be timezone-aware, e.g. tzinfo=QATAR_TZ")

    # 2. All rules are written in Qatar local time, so convert first. 07:00 UTC becomes
    #    10:00 Qatar (UTC+3), and 22:00 UTC on 31 May becomes 01:00 on 1 June.
    local = hour_start.astimezone(QATAR_TZ)

    status = Status.SAFE
    reasons: list[str] = []

    # 3. Summer midday ban. Two intervals overlap when each starts before the other ends:
    #    the hour [local, local + 1h) overlaps the ban [10:00, 15:30) when
    #    local < 15:30 and local + 1h > 10:00. That is why the 15:00 hour is banned (it
    #    covers 15:00-15:30) but the 09:00 hour is not (it ends exactly at 10:00).
    if _in_ban_season(local):
        ban_start = datetime.combine(local.date(), BAN_FROM, tzinfo=QATAR_TZ)
        ban_end = datetime.combine(local.date(), BAN_UNTIL, tzinfo=QATAR_TZ)
        if local < ban_end and local + ONE_HOUR > ban_start:
            reasons.append(Reason.SUMMER_MIDDAY_BAN)
            status = Status.STOP

    # 4. WBGT rules. Exactly one branch applies, so `elif` keeps them exclusive.
    #    max() works because Status is an IntEnum ordered SAFE < CAUTION < STOP, so a
    #    CAUTION reason never downgrades an hour that the ban already made STOP.
    if wbgt_c is None:
        reasons.append(Reason.WBGT_MISSING)
        status = max(status, Status.CAUTION)
    elif wbgt_c > WBGT_LIMIT_C:  # strictly above: 32.1 itself is not a stop
        reasons.append(Reason.WBGT_OVER_LIMIT)
        status = Status.STOP
    elif wbgt_c >= CAUTION_FROM_C:
        reasons.append(Reason.WBGT_NEAR_LIMIT)
        status = max(status, Status.CAUTION)

    return Decision(hour_start=local, status=status, reasons=reasons)


def _in_ban_season(local: datetime) -> bool:
    """True from 1 June to 15 September inclusive, in any year."""
    return BAN_SEASON_START <= (local.month, local.day) <= BAN_SEASON_END


def longest_safe_window(decisions: list[Decision]) -> tuple[datetime, datetime] | None:
    """The longest run of consecutive SAFE hours, as (start, end).

    decisions are sorted by hour_start. Hours are consecutive only if each starts exactly
    one hour after the previous one (a missing hour breaks the run). end is the end of
    the last SAFE hour (its hour_start + 1 hour). If two runs are equally long, return
    the earlier one. If no hour is SAFE, return None.
    """
    best: tuple[datetime, datetime] | None = None
    run_start: datetime | None = None  # start of the SAFE run we are inside, if any
    run_end: datetime | None = None  # end of the last hour added to that run

    for d in decisions:
        if d.status is not Status.SAFE:
            run_start = run_end = None  # an unsafe hour ends the run
            continue
        if run_end is not None and d.hour_start == run_end:
            run_end = d.hour_start + ONE_HOUR  # next consecutive hour: extend the run
        else:
            run_start, run_end = d.hour_start, d.hour_start + ONE_HOUR  # start a new run
        # Keep the run only if strictly longer than the best so far. Using ">" rather
        # than ">=" is what makes ties go to the earlier window.
        assert run_start is not None
        if best is None or run_end - run_start > best[1] - best[0]:
            best = (run_start, run_end)

    return best


__all__ = [
    "CAUTION_FROM_C",
    "QATAR_TZ",
    "WBGT_LIMIT_C",
    "Decision",
    "Reason",
    "Status",
    "assess_hour",
    "longest_safe_window",
]
