"""What the assistant is allowed to know: functions over SafeShift's own data.

The language model never sees the database. It asks for one of these tools by name, the
API runs it, and the model writes its answer from the result. Results are kept small so a
whole conversation fits comfortably in the free tier.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine, text

from safeshift.api import services
from safeshift.rules import (
    BAN_FROM,
    BAN_SEASON_END,
    BAN_SEASON_START,
    BAN_UNTIL,
    CAUTION_FROM_C,
    QATAR_TZ,
    WBGT_LIMIT_C,
)

# ---------------------------------------------------------------------------- places


@dataclass(frozen=True)
class Place:
    name: str
    arabic: str
    lat: float
    lon: float
    aliases: tuple[str, ...] = ()


PLACES = (
    Place("Doha", "الدوحة", 25.2854, 51.5310, ("doha city", "corniche", "الكورنيش")),
    Place("West Bay", "الخليج الغربي", 25.3220, 51.5300, ("dafna", "الدفنة")),
    Place("Lusail", "لوسيل", 25.4200, 51.4900),
    Place("The Pearl", "اللؤلؤة", 25.3700, 51.5500, ("pearl", "اللؤلؤة قطر")),
    Place(
        "Al Rayyan", "الريان", 25.2919, 51.4244, ("rayyan", "education city", "المدينة التعليمية")
    ),
    Place("Industrial Area", "المنطقة الصناعية", 25.1900, 51.4300, ("sanaiya", "الصناعية")),
    Place("Al Wakrah", "الوكرة", 25.1715, 51.6034, ("wakra", "wakrah")),
    Place("Hamad Port", "ميناء حمد", 25.0100, 51.6000, ("port",)),
    Place("Mesaieed", "مسيعيد", 24.9900, 51.5500, ("umm said", "أم سعيد")),
    Place("Umm Salal", "أم صلال", 25.4100, 51.4000),
    Place("Al Khor", "الخور", 25.6840, 51.5050, ("khor",)),
    Place("Ras Laffan", "راس لفان", 25.9100, 51.5500, ("رأس لفان", "laffan")),
    Place("Al Shamal", "الشمال", 26.1300, 51.2000, ("madinat ash shamal", "مدينة الشمال")),
    Place("Dukhan", "دخان", 25.4300, 50.7900),
    Place(
        "Hamad International Airport",
        "مطار حمد الدولي",
        25.2731,
        51.6081,
        ("hamad airport", "airport", "المطار"),
    ),
)


def _norm(s: str) -> str:
    """Lower-case, drop accents and Arabic diacritics, unify alef/teh marbuta forms."""
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub("[إأآ]", "ا", s).replace("ة", "ه").replace("ى", "ي")
    s = re.sub(r"^(al[- ]|el[- ]|ال)", "", s.strip())
    return re.sub(r"[^\w\s]", " ", s).strip()


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def find_place(name: str) -> Place | None:
    want = _norm(name)
    if not want:
        return None
    for p in PLACES:
        if want in {_norm(n) for n in (p.name, p.arabic, *p.aliases)}:
            return p
    for p in PLACES:  # then partial matches, e.g. "lusail marina"
        if any(_norm(n) in want or want in _norm(n) for n in (p.name, p.arabic, *p.aliases)):
            return p
    return None


# ---------------------------------------------------------------------------- tools

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "get_site_forecast",
        "description": (
            "Hour-by-hour heat-stress forecast (WBGT, safe/caution/stop and why) for one place "
            "in Qatar, with each day's safe hours, best safe window and hottest hour. Give a "
            "place name (English or Arabic) or latitude and longitude."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "place": {"type": "string", "description": "Place name, e.g. Lusail or لوسيل"},
                "lat": {"type": "number"},
                "lon": {"type": "number"},
                "date": {
                    "type": "string",
                    "description": "Qatar date YYYY-MM-DD to show hourly detail for. "
                    "Omit for today and tomorrow.",
                },
            },
        },
    },
    {
        "type": "function",
        "name": "get_country_overview",
        "description": (
            "How much of Qatar is safe, caution or stop at one forecast hour, the hottest "
            "place, and whether the summer midday ban applies. Omit time for the next hour."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "time": {
                    "type": "string",
                    "description": "Qatar time, e.g. 2026-12-10T13:00",
                }
            },
        },
    },
    {
        "type": "function",
        "name": "get_rules",
        "description": "The heat-stress rules SafeShift applies and what each status means.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "get_accuracy",
        "description": (
            "How accurate SafeShift's forecast has been against Doha airport observations, "
            "and whether the machine-learning correction is in use."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
]


class ToolError(Exception):
    """A tool could not answer; the message is shown to the model."""


def _place_label(args: dict[str, Any]) -> tuple[str, float, float]:
    if args.get("place"):
        p = find_place(str(args["place"]))
        if p is None:
            known = ", ".join(x.name for x in PLACES)
            raise ToolError(
                f"Unknown place '{args['place']}'. Known places: {known}. "
                "Or ask the user for latitude and longitude."
            )
        return p.name, p.lat, p.lon
    if args.get("lat") is not None and args.get("lon") is not None:
        lat, lon = float(args["lat"]), float(args["lon"])
        return f"{lat:.3f} N, {lon:.3f} E", lat, lon
    raise ToolError("Give a place name or latitude and longitude.")


def _until(end: datetime) -> str:
    """End of a window; midnight is written as 24:00 of the day before, as on the site."""
    local = end.astimezone(QATAR_TZ)
    if local.hour == 0 and local.minute == 0:
        return f"{(local - timedelta(days=1)):%Y-%m-%d} 24:00"
    return f"{local:%Y-%m-%d %H:%M}"


def get_site_forecast(engine: Engine, args: dict[str, Any], now: datetime) -> dict[str, Any]:
    label, lat, lon = _place_label(args)
    try:
        f = services.forecast_for(engine, lat, lon)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    if not f.hours:
        raise ToolError("No forecast is stored for this location yet.")
    today = now.astimezone(QATAR_TZ).date().isoformat()
    want = args.get("date")
    days = [want] if want else [d.date.isoformat() for d in f.days[:2]]
    hours = [
        {
            "time": h.time.strftime("%Y-%m-%d %H:%M"),
            "status": h.status,
            "wbgt": h.wbgt,
            "why": h.reasons,
        }
        for h in f.hours
        if h.time.date().isoformat() in days
    ]
    if want and not hours:
        raise ToolError(
            f"No forecast for {want}. Forecast covers {f.days[0].date} to {f.days[-1].date}."
        )
    return {
        "place": label,
        "grid_point_km_away": round(f.grid_point.distance_km, 1),
        "forecast_issued": f.issued_at.strftime("%Y-%m-%d %H:%M") if f.issued_at else None,
        "stale": f.stale,
        "today": today,
        "days": [
            {
                "date": d.date.isoformat(),
                "safe_hours": d.safe_hours,
                "caution_hours": d.caution_hours,
                "stop_hours": d.stop_hours,
                "hottest": None
                if d.peak_time is None
                else {"time": d.peak_time.strftime("%H:%M"), "wbgt": d.peak_wbgt},
                "longest_safe_window": None
                if d.longest_safe_window is None
                else {
                    "from": d.longest_safe_window.start.strftime("%Y-%m-%d %H:%M"),
                    "until": _until(d.longest_safe_window.end),
                },
            }
            for d in f.days
        ],
        "hours": hours,
        "times_are": "Qatar time (UTC+3), start of each hour",
    }


def get_country_overview(engine: Engine, args: dict[str, Any], now: datetime) -> dict[str, Any]:
    s = services.map_series(engine, now=now)
    if not s.times:
        raise ToolError("No forecast is loaded yet.")
    i = 0
    if args.get("time"):
        try:
            t = datetime.fromisoformat(str(args["time"]))
        except ValueError as exc:
            raise ToolError("time must look like 2026-12-10T13:00") from exc
        t = t.replace(tzinfo=QATAR_TZ) if t.tzinfo is None else t
        matches = [k for k, x in enumerate(s.times) if x == t.replace(minute=0, second=0)]
        if not matches:
            raise ToolError(
                f"No forecast for that hour. Forecast runs {s.times[0]:%Y-%m-%d %H:%M} "
                f"to {s.times[-1]:%Y-%m-%d %H:%M} Qatar time."
            )
        i = matches[0]
    status, wbgt = s.status[i], s.wbgt[i]
    n = len(status) or 1
    known = [(w, p) for w, p in zip(wbgt, s.points, strict=True) if w is not None]
    hottest = max(known, key=lambda x: x[0]) if known else None
    near = None
    if hottest:
        near = min(PLACES, key=lambda p: distance_km(p.lat, p.lon, hottest[1].lat, hottest[1].lon))
    return {
        "time": s.times[i].strftime("%Y-%m-%d %H:%M"),
        "summer_midday_ban": s.ban[i],
        "share_of_qatar": {
            "safe": round(status.count(0) / n, 2),
            "caution": round(status.count(1) / n, 2),
            "stop": round(status.count(2) / n, 2),
        },
        "hottest": None
        if hottest is None
        else {"wbgt": hottest[0], "near": near.name if near else None},
        "forecast_runs_until": s.times[-1].strftime("%Y-%m-%d %H:%M"),
    }


def get_rules(engine: Engine, args: dict[str, Any], now: datetime) -> dict[str, Any]:
    (sm, sd), (em, ed) = BAN_SEASON_START, BAN_SEASON_END
    return {
        "source": "Qatar Ministerial Decision No. 17 of 2021, plus SafeShift's caution margin",
        "rules": [
            f"Summer midday ban: from {sd}/{sm} to {ed}/{em} (day/month), outdoor work stops "
            f"{BAN_FROM:%H:%M}-{BAN_UNTIL:%H:%M} whatever the weather. An hour that overlaps "
            "the ban at all is a stop hour.",
            f"WBGT above {WBGT_LIMIT_C} °C at any time of year: stop outdoor work.",
            f"WBGT from {CAUTION_FROM_C} to {WBGT_LIMIT_C} °C: caution (SafeShift's own margin, "
            "because forecasts can be 1-2 °C out): water, shade and rest breaks.",
            "No WBGT for an hour: caution; missing data is never treated as safe.",
            "Otherwise: safe for normal outdoor work. "
            "When several rules apply, the strictest wins.",
        ],
        "about_wbgt": "Wet bulb globe temperature combines humidity (70%), sun and hot "
        "surfaces (20%) and air temperature (10%).",
        "limits": "A planning forecast for an 11 km grid, not an on-site measurement. "
        "The site's heat-stress plan and on-site readings come first.",
    }


def get_accuracy(engine: Engine, args: dict[str, Any], now: datetime) -> dict[str, Any]:
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT created_at, deployed, reason, report FROM model_run "
                "ORDER BY id DESC LIMIT 1"
            )
        ).one_or_none()
    if row is None:
        raise ToolError("The accuracy check has not run yet.")
    v = row.report.get("variants", {})
    used = v.get("deployed" if row.deployed else "raw")
    out: dict[str, Any] = {
        "checked_at": row.created_at.astimezone(QATAR_TZ).strftime("%Y-%m-%d %H:%M"),
        "correction_in_use": row.deployed,
        "reason": row.reason,
        "test_period": row.report.get("test"),
        "stations": "Hamad and Doha international airports (both in Doha)",
    }
    if used:
        c = used["status"]["confusion"]
        out["in_use"] = {
            "wbgt_mean_error_c": used["wbgt"]["mae"],
            "status_matched_share": used["status"]["accuracy"],
            "stop_hours": used["status"]["stop_hours"],
            "stop_hours_forecast_as": {"stop": c[2][2], "caution": c[2][1], "safe": c[2][0]},
        }
    return out


Tool = Callable[[Engine, dict[str, Any], datetime], dict[str, Any]]
RUNNERS: dict[str, Tool] = {
    "get_site_forecast": get_site_forecast,
    "get_country_overview": get_country_overview,
    "get_rules": get_rules,
    "get_accuracy": get_accuracy,
}
SOURCE_LABEL = {
    "get_site_forecast": "Site forecast",
    "get_country_overview": "Country map",
    "get_rules": "Heat-stress rules",
    "get_accuracy": "Accuracy check",
}
