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

------------------------------------------------------------------------------------
EXERCISE (Ali): implement assess_hour and longest_safe_window below until
`pytest tests/test_rules.py` passes. The tests are the full specification; read them.
About 40-60 lines. Don't edit the tests.
------------------------------------------------------------------------------------
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta  # noqa: F401  (you will need timedelta)
from enum import IntEnum
from zoneinfo import ZoneInfo

QATAR_TZ = ZoneInfo("Asia/Qatar")
WBGT_LIMIT_C = 32.1
CAUTION_FROM_C = 30.1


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
    raise NotImplementedError("Rules engine exercise: see the module docstring")


def longest_safe_window(decisions: list[Decision]) -> tuple[datetime, datetime] | None:
    """The longest run of consecutive SAFE hours, as (start, end).

    decisions are sorted by hour_start. Hours are consecutive only if each starts exactly
    one hour after the previous one (a missing hour breaks the run). end is the end of
    the last SAFE hour (its hour_start + 1 hour). If two runs are equally long, return
    the earlier one. If no hour is SAFE, return None.
    """
    raise NotImplementedError("Rules engine exercise: see the module docstring")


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
