"""Station-calibrated correction of the forecast's temperature and dewpoint.

Weather models are systematically wrong in places: along the Gulf coast they often get
humidity wrong as the sea breeze comes and goes. Because humidity carries 70% of WBGT, a
small dewpoint error moves heat-stress decisions. This module learns those errors from a
year of archived forecasts (what the model said) paired with airport observations (what
happened), then corrects the live forecast.

How it is judged (fixed before any result was seen):

* Hold out 1 September to 30 November 2026 (Qatar dates) for testing; train only on the
  hours before it.
* Compare the raw forecast, a per-hour average-bias correction, and gradient boosting.
* Deploy the correction only if, on the test period, it misses no more stop hours than the
  raw forecast and has a lower WBGT error. Otherwise no correction is used.
* When deployed, decisions use the higher of raw and corrected WBGT, so the correction can
  raise a warning but never lower one. That also keeps it safe to apply away from Doha,
  where both airports are.

"Observed WBGT" combines the airport's measured temperature, humidity and wind with the
reanalysis estimate of sunshine at that point, because airports do not measure sunshine.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sqlalchemy import Engine, text

from safeshift.rules import CAUTION_FROM_C as WBGT_CAUTION_C
from safeshift.rules import QATAR_TZ, WBGT_LIMIT_C
from safeshift.wbgt import liljegren_wbgt

TEST_START = date(2026, 9, 1)
TEST_END = date(2026, 11, 30)
MIN_TRAIN_ROWS = 500
MIN_TEST_ROWS = 100
KNOTS_TO_MS = 0.514444
FEATURES = ["t_fc", "td_fc", "rh_fc", "wind_fc", "solar_fc", "hour_sin", "hour_cos"]

# ---------------------------------------------------------------------------- humidity


def dewpoint_c(t: np.ndarray, rh: np.ndarray) -> np.ndarray:
    """Magnus formula (Alduchov and Eskridge 1996 constants)."""
    a, b = 17.625, 243.04
    gamma = np.log(np.clip(rh, 0.1, 100) / 100) + a * t / (b + t)
    out: np.ndarray = b * gamma / (a - gamma)
    return out


def relative_humidity(t: np.ndarray, td: np.ndarray) -> np.ndarray:
    a, b = 17.625, 243.04
    rh: np.ndarray = np.clip(100 * np.exp(a * td / (b + td) - a * t / (b + t)), 1.0, 100.0)
    return rh


# ---------------------------------------------------------------------------- data

PAIRS_SQL = """
SELECT o.station_id, o.ts, o.temperature_c AS t_obs, o.dewpoint_c AS td_obs,
       o.wind_speed_kt * :kt AS wind_obs,
       g.lat, g.lon,
       f.temperature_2m AS t_fc, f.relative_humidity_2m AS rh_fc, f.wind_speed_10m AS wind_fc,
       f.shortwave_radiation AS solar_fc, f.surface_pressure AS pressure_fc,
       r.shortwave_radiation AS solar_obs, r.surface_pressure AS pressure_obs
FROM station_obs o
JOIN station s ON s.id = o.station_id
CROSS JOIN LATERAL (
    SELECT id, lat, lon FROM grid_point WHERE grid = 'wx_0.10'
    ORDER BY geom <-> s.geom LIMIT 1
) g
JOIN weather_hourly f ON f.dataset = 2 AND f.point_id = g.id AND f.ts = o.ts
JOIN weather_hourly r ON r.dataset = 1 AND r.point_id = g.id AND r.ts = o.ts
WHERE o.temperature_c IS NOT NULL AND o.dewpoint_c IS NOT NULL AND o.wind_speed_kt IS NOT NULL
ORDER BY o.ts, o.station_id
"""


def load_pairs(engine: Engine) -> pd.DataFrame:
    """Each airport hour with the archived forecast at the nearest grid point."""
    with engine.connect() as conn:
        rows = conn.execute(text(PAIRS_SQL), {"kt": KNOTS_TO_MS}).mappings().all()
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return prepare(df).dropna(subset=["t_fc", "rh_fc", "wind_fc", "solar_fc", "pressure_fc"])


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Add the model's features and the observed WBGT."""
    df = df.copy()
    local = df["ts"].dt.tz_convert(QATAR_TZ)
    df["qatar_date"] = local.dt.date
    df["hour"] = local.dt.hour
    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
    df["td_fc"] = dewpoint_c(df["t_fc"].to_numpy(float), df["rh_fc"].to_numpy(float))
    df["wbgt_fc"] = wbgt(df, df["t_fc"].to_numpy(float), df["td_fc"].to_numpy(float))
    if "t_obs" in df:
        df["wbgt_obs"] = liljegren_wbgt(
            _times(df),
            df["lat"].to_numpy(float),
            df["lon"].to_numpy(float),
            df["t_obs"].to_numpy(float),
            relative_humidity(df["t_obs"].to_numpy(float), df["td_obs"].to_numpy(float)),
            df["wind_obs"].to_numpy(float),
            df["solar_obs"].to_numpy(float),
            df["pressure_obs"].to_numpy(float),
        ).wbgt
    return df


def _times(df: pd.DataFrame) -> np.ndarray:
    out: np.ndarray = df["ts"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[s]")
    return out


def wbgt(df: pd.DataFrame, t: np.ndarray, td: np.ndarray) -> np.ndarray:
    """WBGT from the forecast's wind, sunshine and pressure with the given temperature/dewpoint."""
    return liljegren_wbgt(
        _times(df),
        df["lat"].to_numpy(float),
        df["lon"].to_numpy(float),
        t,
        relative_humidity(t, td),
        df["wind_fc"].to_numpy(float),
        df["solar_fc"].to_numpy(float),
        df["pressure_fc"].to_numpy(float),
    ).wbgt


# ---------------------------------------------------------------------------- models


class HourlyBias:
    """Baseline: add the average past error for each hour of the day."""

    def fit(self, df: pd.DataFrame) -> HourlyBias:
        self.dt = (df["t_obs"] - df["t_fc"]).groupby(df["hour"]).mean()
        self.dtd = (df["td_obs"] - df["td_fc"]).groupby(df["hour"]).mean()
        return self

    def predict(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        dt = df["hour"].map(self.dt).fillna(0).to_numpy(float)
        dtd = df["hour"].map(self.dtd).fillna(0).to_numpy(float)
        return df["t_fc"].to_numpy(float) + dt, df["td_fc"].to_numpy(float) + dtd


class Boosted:
    """Gradient boosting on the forecast's own values and the time of day."""

    def __init__(self) -> None:
        params: dict[str, Any] = {
            "max_iter": 300,
            "learning_rate": 0.05,
            "max_leaf_nodes": 15,
            "min_samples_leaf": 40,
            "l2_regularization": 1.0,
            "random_state": 0,
        }
        self.t = HistGradientBoostingRegressor(**params)
        self.td = HistGradientBoostingRegressor(**params)

    def fit(self, df: pd.DataFrame) -> Boosted:
        x = df[FEATURES].to_numpy(float)
        self.t.fit(x, (df["t_obs"] - df["t_fc"]).to_numpy(float))
        self.td.fit(x, (df["td_obs"] - df["td_fc"]).to_numpy(float))
        return self

    def predict(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        x = df[FEATURES].to_numpy(float)
        t = df["t_fc"].to_numpy(float) + self.t.predict(x)
        td = df["td_fc"].to_numpy(float) + self.td.predict(x)
        return t, np.minimum(td, t)  # dewpoint can't exceed temperature


# ---------------------------------------------------------------------------- evaluation


def category(w: np.ndarray) -> np.ndarray:
    """0 safe, 1 caution, 2 stop, from WBGT alone (the midday ban is a calendar rule)."""
    return np.where(w > WBGT_LIMIT_C, 2, np.where(w > WBGT_CAUTION_C, 1, 0))


def _err(pred: np.ndarray, obs: np.ndarray) -> dict[str, float]:
    d = pred - obs
    return {
        "mae": round(float(np.mean(np.abs(d))), 3),
        "bias": round(float(np.mean(d)), 3),
        "rmse": round(float(np.sqrt(np.mean(d**2))), 3),
    }


def score(test: pd.DataFrame, t: np.ndarray, td: np.ndarray, w: np.ndarray) -> dict[str, Any]:
    obs = test["wbgt_obs"].to_numpy(float)
    truth, pred = category(obs), category(w)
    confusion = [[int(np.sum((truth == i) & (pred == j))) for j in range(3)] for i in range(3)]
    by_hour = pd.Series(w - obs).groupby(test["hour"].to_numpy()).mean()
    return {
        "temperature": _err(t, test["t_obs"].to_numpy(float)),
        "dewpoint": _err(td, test["td_obs"].to_numpy(float)),
        "wbgt": _err(w, obs),
        "status": {
            "accuracy": round(float(np.mean(truth == pred)), 4),
            "stop_hours": int(np.sum(truth == 2)),
            "missed_stop": int(np.sum((truth == 2) & (pred < 2))),
            "false_stop": int(np.sum((truth < 2) & (pred == 2))),
            "missed_caution_or_stop": int(np.sum((truth >= 1) & (pred == 0))),
            "confusion": confusion,  # rows: observed safe/caution/stop; columns: forecast
        },
        "wbgt_bias_by_hour": {int(h): round(float(v), 3) for h, v in by_hour.items()},
    }


@dataclass
class Result:
    deployed: bool
    reason: str
    report: dict[str, Any]
    model: Boosted | None


def train_and_evaluate(pairs: pd.DataFrame) -> Result:
    if pairs.empty:
        return Result(False, "no paired forecast and airport data yet", {"rows": 0}, None)
    pairs = pairs.dropna(subset=["wbgt_fc", "wbgt_obs"])
    # Train only on hours before the test period, so the model never sees anything later.
    train = pairs[pairs["qatar_date"] < TEST_START]
    test = pairs[(pairs["qatar_date"] >= TEST_START) & (pairs["qatar_date"] <= TEST_END)]
    report: dict[str, Any] = {
        "train": {"rows": len(train), "start": _d(train), "end": _d(train, last=True)},
        "test": {"rows": len(test), "start": TEST_START.isoformat(), "end": TEST_END.isoformat()},
        "stations": sorted(pairs["station_id"].unique().tolist()),
        "features": FEATURES,
        "rule": "deploy if the test period has no more missed stop hours and a lower WBGT MAE",
    }
    if len(train) < MIN_TRAIN_ROWS or len(test) < MIN_TEST_ROWS:
        return Result(False, "not enough paired data to train and test", report, None)

    raw_t, raw_td = test["t_fc"].to_numpy(float), test["td_fc"].to_numpy(float)
    raw_w = test["wbgt_fc"].to_numpy(float)
    bias_t, bias_td = HourlyBias().fit(train).predict(test)
    boosted = Boosted().fit(train)
    b_t, b_td = boosted.predict(test)
    b_w = wbgt(test, b_t, b_td)
    report["variants"] = {
        "raw": score(test, raw_t, raw_td, raw_w),
        "hourly_bias": score(test, bias_t, bias_td, wbgt(test, bias_t, bias_td)),
        "boosted": score(test, b_t, b_td, b_w),
        # What the site would use: the higher of raw and corrected.
        "deployed": score(test, np.maximum(raw_t, b_t), b_td, np.maximum(raw_w, b_w)),
    }
    raw, dep = report["variants"]["raw"], report["variants"]["deployed"]
    fewer_or_equal_misses = dep["status"]["missed_stop"] <= raw["status"]["missed_stop"]
    lower_error = dep["wbgt"]["mae"] < raw["wbgt"]["mae"]
    if not (fewer_or_equal_misses and lower_error):
        why = (
            "missed more stop hours"
            if not fewer_or_equal_misses
            else "did not lower the WBGT error"
        )
        return Result(False, f"correction not used: on the test period it {why}", report, None)
    # Passed: refit on every paired hour for use on the live forecast.
    return Result(
        True, "correction passed the test period and is in use", report, Boosted().fit(pairs)
    )


def _d(df: pd.DataFrame, last: bool = False) -> str | None:
    if df.empty:
        return None
    d: date = df["qatar_date"].max() if last else df["qatar_date"].min()
    return d.isoformat()


# ---------------------------------------------------------------------------- apply

LIVE_SQL = """
SELECT f.point_id, f.ts, g.lat, g.lon, f.temperature_2m AS t_fc, f.relative_humidity_2m AS rh_fc,
       f.wind_speed_10m AS wind_fc, f.shortwave_radiation AS solar_fc,
       f.surface_pressure AS pressure_fc
FROM weather_forecast f JOIN grid_point g ON g.id = f.point_id
"""


def apply_to_forecast(engine: Engine, model: Boosted | None) -> int:
    """Write wbgt_corrected for every live forecast hour, or clear it when not deployed."""
    with engine.begin() as conn:
        if model is None:
            conn.execute(text("UPDATE weather_forecast SET wbgt_corrected = NULL"))
            return 0
        live = pd.DataFrame(conn.execute(text(LIVE_SQL)).mappings().all())
        if live.empty:
            return 0
        live["ts"] = pd.to_datetime(live["ts"], utc=True)
        live = prepare(live.dropna(subset=["t_fc", "rh_fc", "wind_fc", "solar_fc", "pressure_fc"]))
        t, td = model.predict(live)
        w = wbgt(live, t, td)
        conn.execute(
            text(
                "UPDATE weather_forecast SET wbgt_corrected = :w WHERE point_id = :p AND ts = :ts"
            ),
            [
                {
                    "w": None if np.isnan(v) else round(float(v), 2),
                    "p": int(p),
                    "ts": ts.to_pydatetime(),
                }
                for v, p, ts in zip(w, live["point_id"], live["ts"], strict=True)
            ],
        )
        return len(live)


def run(engine: Engine, log: Any = print) -> Result:
    """Train, evaluate, apply to the live forecast and record the run."""
    import json

    result = train_and_evaluate(load_pairs(engine))
    updated = apply_to_forecast(engine, result.model)
    result.report["live_hours_corrected"] = updated
    result.report["finished_at"] = datetime.now(UTC).isoformat()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO model_run (deployed, reason, report) "
                "VALUES (:d, :r, CAST(:j AS jsonb))"
            ),
            {"d": result.deployed, "r": result.reason, "j": json.dumps(result.report)},
        )
    log(f"forecast correction: {result.reason} ({updated} live hours corrected)")
    for name, v in result.report.get("variants", {}).items():
        s = v["status"]
        log(
            f"  {name:12s} WBGT MAE {v['wbgt']['mae']:.2f} bias {v['wbgt']['bias']:+.2f} | "
            f"status accuracy {s['accuracy']:.3f}, "
            f"missed stop {s['missed_stop']}/{s['stop_hours']}, false stop {s['false_stop']}"
        )
    return result
