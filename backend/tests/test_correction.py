"""Forecast correction tests.

All weather here is SYNTHETIC: a smooth made-up climate with a planted forecast error, so
the tests can check that the correction finds a known error and that the deployment rule
rejects a correction that doesn't help. None of it is real data.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import Engine, text

from safeshift.ingest.grid_setup import setup
from safeshift.ml.correction import (
    apply_to_forecast,
    category,
    dewpoint_c,
    prepare,
    relative_humidity,
    run,
    train_and_evaluate,
)

LAT, LON = 25.3, 51.6  # near Hamad airport


def synthetic_year(dry_afternoon_bias: float, seed: int = 1) -> pd.DataFrame:
    """One SYNTHETIC year of hourly 'truth', forecast and observation at one point."""
    rng = np.random.default_rng(seed)
    # Runs past the test period on purpose: those hours must not be used for training.
    ts = pd.date_range("2025-12-01", "2026-12-09 23:00", freq="h", tz="UTC")
    local_hour = ((ts.hour + 3) % 24).to_numpy()
    day = ts.day_of_year.to_numpy()
    season = -np.cos(2 * np.pi * (day - 15) / 365)  # -1 in January, +1 in July
    diurnal = np.sin(np.pi * (local_hour - 6) / 12).clip(0)
    t_true = 25 + 9 * season + 7 * diurnal
    td_true = 14 + 8 * season + 3 * (1 - diurnal)
    solar = 950 * diurnal * (0.85 + 0.15 * season)
    # The planted error: the forecast is too dry from 11:00 to 17:00 (a missed sea breeze).
    afternoon = (local_hour >= 11) & (local_hour <= 17)
    td_fc = td_true - dry_afternoon_bias * afternoon + rng.normal(0, 0.6, len(ts))
    t_fc = t_true + rng.normal(0, 0.6, len(ts))
    df = pd.DataFrame(
        {
            "station_id": "OTHH",
            "ts": ts,
            "lat": LAT,
            "lon": LON,
            "t_obs": t_true + rng.normal(0, 0.3, len(ts)),
            "td_obs": np.minimum(td_true + rng.normal(0, 0.3, len(ts)), t_true),
            "wind_obs": 4.0,
            "solar_obs": solar,
            "pressure_obs": 1005.0,
            "t_fc": t_fc,
            "rh_fc": relative_humidity(t_fc, np.minimum(td_fc, t_fc)),
            "wind_fc": 4.0,
            "solar_fc": solar,
            "pressure_fc": 1005.0,
        }
    )
    return prepare(df)


def test_humidity_conversions_round_trip() -> None:
    t = np.array([20.0, 35.0, 45.0])
    rh = np.array([30.0, 60.0, 90.0])
    assert np.allclose(relative_humidity(t, dewpoint_c(t, rh)), rh, atol=1e-6)


def test_categories_match_the_rules() -> None:
    assert category(np.array([30.0, 30.2, 32.1, 32.2])).tolist() == [0, 1, 1, 2]


def test_finds_and_fixes_a_planted_dry_bias() -> None:
    result = train_and_evaluate(synthetic_year(dry_afternoon_bias=4.0))
    v = result.report["variants"]
    assert result.deployed, result.reason
    assert result.report["test"]["rows"] == 91 * 24  # 1 Sep to 30 Nov
    assert result.report["train"]["end"] == "2026-08-31"  # nothing after the test starts
    # Raw forecast is too dry, so its WBGT runs low in the afternoon...
    assert v["raw"]["dewpoint"]["bias"] < -1.0  # -4 °C for 7 of 24 hours
    assert v["raw"]["wbgt_bias_by_hour"][14] < -1.0
    # ...and the model removes most of that.
    assert abs(v["boosted"]["dewpoint"]["bias"]) < 0.5
    assert v["boosted"]["wbgt"]["mae"] < 0.6 * v["raw"]["wbgt"]["mae"]
    assert v["deployed"]["status"]["missed_stop"] <= v["raw"]["status"]["missed_stop"]


def test_rejects_a_correction_that_does_not_help() -> None:
    result = train_and_evaluate(synthetic_year(dry_afternoon_bias=0.0, seed=2))
    assert not result.deployed
    assert result.model is None
    assert result.reason.startswith("correction not used")


def test_refuses_to_train_without_enough_data() -> None:
    result = train_and_evaluate(synthetic_year(4.0).iloc[:200])
    assert not result.deployed
    assert "not enough" in result.reason


def test_end_to_end_with_the_database(clean_data: Engine) -> None:
    setup(clean_data)
    # 40 SYNTHETIC days (August for training, September for testing) at Hamad's grid point.
    year = synthetic_year(dry_afternoon_bias=4.0)
    days = year[(year["ts"] >= "2026-08-01") & (year["ts"] < "2026-09-10")]
    with clean_data.begin() as conn:
        point = conn.execute(
            text(
                "SELECT g.id FROM grid_point g, station s "
                "WHERE s.id = 'OTHH' AND g.grid = 'wx_0.10' ORDER BY g.geom <-> s.geom LIMIT 1"
            )
        ).scalar_one()
        rows = [r._asdict() for r in days.itertuples(index=False)]
        conn.execute(
            text(
                "INSERT INTO station_obs (station_id, ts, temperature_c, dewpoint_c, "
                "wind_speed_kt) VALUES ('OTHH', :ts, :t_obs, :td_obs, :wind_obs / 0.514444)"
            ),
            rows,
        )
        for dataset, prefix in [(1, "obs"), (2, "fc")]:
            conn.execute(
                text(
                    "INSERT INTO weather_hourly (dataset, point_id, ts, temperature_2m, "
                    "relative_humidity_2m, wind_speed_10m, shortwave_radiation, surface_pressure) "
                    f"VALUES ({dataset}, {point}, :ts, :t_fc, :rh_fc, :wind_fc, "
                    f":solar_{prefix}, :pressure_{prefix})"
                ),
                rows,
            )
        # A live forecast for tomorrow afternoon, dry like the archive.
        noon = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(days=1)
        conn.execute(
            text(
                "INSERT INTO weather_forecast (point_id, ts, issued_at, temperature_2m, "
                "relative_humidity_2m, wind_speed_10m, shortwave_radiation, surface_pressure, "
                "wbgt) VALUES (:p, :ts, :ts, 38, 25, 4, 800, 1005, 29)"
            ),
            {"p": point, "ts": noon},
        )

    result = run(clean_data, log=lambda _: None)
    assert result.deployed, result.reason
    with clean_data.connect() as conn:
        stored = conn.execute(text("SELECT deployed, reason, report FROM model_run")).one()
        corrected = conn.execute(text("SELECT wbgt_corrected FROM weather_forecast")).scalar_one()
    assert stored.deployed and stored.report["stations"] == ["OTHH"]
    assert corrected is not None

    # A run that doesn't deploy clears the corrected values.
    apply_to_forecast(clean_data, None)
    with clean_data.connect() as conn:
        assert (
            conn.execute(text("SELECT wbgt_corrected FROM weather_forecast")).scalar_one() is None
        )


@pytest.mark.parametrize("bias", [4.0])
def test_correction_is_deterministic(bias: float) -> None:
    a = train_and_evaluate(synthetic_year(bias)).report["variants"]["boosted"]["wbgt"]
    b = train_and_evaluate(synthetic_year(bias)).report["variants"]["boosted"]["wbgt"]
    assert a == b
