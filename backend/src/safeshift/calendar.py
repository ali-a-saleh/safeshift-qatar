"""Calendar feed (iCalendar, RFC 5545) of a site's upcoming caution and stop periods.

Calendar apps subscribe to the feed's URL and re-download it every few hours, so a saved
site's heat warnings appear as events, with a reminder an hour before each stop period.
The URL carries a long random code instead of a login, because calendar apps can't log in.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from safeshift.api.schemas import ForecastOut, HourOut

ONE_HOUR = timedelta(hours=1)
PRODID = "-//SafeShift Qatar//Heat-stress alerts//EN"


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    """Split lines longer than 75 bytes, never inside a UTF-8 character (RFC 5545 3.1)."""
    out: list[str] = []
    cur = ""
    for ch in line:
        if len((cur + ch).encode()) > (75 if not out else 74):
            out.append(cur)
            cur = ""
        cur += ch
    out.append(cur)
    return "\r\n ".join(out)


def _utc(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def periods(hours: list[HourOut]) -> list[tuple[str, list[HourOut]]]:
    """Runs of consecutive caution or stop hours, each with its status."""
    runs: list[tuple[str, list[HourOut]]] = []
    for h in hours:
        if h.status == "safe":
            continue
        last = runs[-1] if runs else None
        if last and last[0] == h.status and last[1][-1].time + ONE_HOUR == h.time:
            last[1].append(h)
        else:
            runs.append((h.status, [h]))
    return runs


def build_feed(
    *,
    site_name: str,
    lat: float,
    lon: float,
    forecast: ForecastOut,
    token: str,
    site_url: str,
    now: datetime,
) -> str:
    plan = f"{site_url.rstrip('/')}/plan?{urlencode({'lat': lat, 'lon': lon, 'site': site_name})}"
    issued = f"{forecast.issued_at:%d %b %H:%M}" if forecast.issued_at else "unknown"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape(f'SafeShift: {site_name}')}",
        "X-WR-TIMEZONE:Asia/Qatar",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
        "X-PUBLISHED-TTL:PT6H",
    ]
    for status, run in periods(forecast.hours):
        start, end = run[0].time, run[-1].time + ONE_HOUR
        peak = max((h.wbgt for h in run if h.wbgt is not None), default=None)
        reasons = sorted({r for h in run for r in h.reasons})
        title = (
            f"Stop outdoor work: {site_name}" if status == "stop" else f"Heat caution: {site_name}"
        )
        what = (
            "Outdoor work must stop."
            if status == "stop"
            else "Close to the limit: extra water, shade and rest breaks."
        )
        description = "\n".join(
            [
                what,
                f"Peak WBGT {peak:.1f} °C." if peak is not None else "WBGT not available.",
                f"Why: {', '.join(r.replace('_', ' ') for r in reasons)}.",
                f"Forecast issued {issued} Qatar time. A planning estimate, not an on-site "
                "measurement; follow your site's heat-stress plan.",
                f"Hour by hour: {plan}",
            ]
        )
        lines += [
            "BEGIN:VEVENT",
            # Stable across refreshes, so calendars update an event instead of duplicating it.
            f"UID:{token[:12]}-{start.astimezone(UTC):%Y%m%dT%H}-{status}@safeshift-qatar",
            f"DTSTAMP:{_utc(now)}",
            f"DTSTART:{_utc(start)}",
            f"DTEND:{_utc(end)}",
            f"SUMMARY:{escape(title)}",
            f"DESCRIPTION:{escape(description)}",
            f"GEO:{lat:.4f};{lon:.4f}",
            f"URL:{plan}",
            "TRANSP:TRANSPARENT",
        ]
        if status == "stop":
            lines += [
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{escape(title)}",
                "TRIGGER:-PT1H",
                "END:VALARM",
            ]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"
