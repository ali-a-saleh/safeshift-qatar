"""Tests for the Liljegren WBGT model.

Physical and astronomical properties that must hold regardless of implementation details.
Comparison against OSHA's reference calculator is in test_wbgt_reference.py.
"""

import numpy as np
import pytest

from safeshift.wbgt import liljegren_wbgt, solar_position

DOHA = (25.29, 51.53)


def wbgt(time: str, ta: float, rh: float, wind: float, solar: float, p: float = 1005.0):
    return liljegren_wbgt([np.datetime64(time)], *DOHA, ta, rh, wind, solar, p)


def test_sun_elevation_at_doha_solar_noon_on_the_solstices() -> None:
    # At solar noon, elevation = 90 - |latitude - declination| (declination ±23.44°).
    # Doha's solar noon is about 08:35 UTC (51.53° E) give or take a few minutes.
    times = np.array(["2026-06-21T08:35", "2026-12-21T08:37"], dtype="datetime64[s]")
    elev, _ = solar_position(times, np.full(2, DOHA[0]), np.full(2, DOHA[1]))
    assert elev[0] == pytest.approx(90 - (DOHA[0] - 23.44), abs=0.4)
    assert elev[1] == pytest.approx(90 - (DOHA[0] + 23.44), abs=0.4)


def test_sun_is_below_horizon_at_local_midnight() -> None:
    elev, _ = solar_position(
        np.array(["2026-06-21T21:00"], dtype="datetime64[s]"), np.array([DOHA[0]]),
        np.array([DOHA[1]]),
    )  # fmt: skip
    assert elev[0] < -30


def test_wbgt_is_the_weighted_sum_of_its_parts() -> None:
    r = wbgt("2026-07-15T09:00", 45, 25, 3, 950)
    assert r.wbgt[0] == pytest.approx(
        0.7 * r.natural_wet_bulb[0] + 0.2 * r.globe[0] + 0.1 * 45, abs=1e-9
    )


def test_sun_raises_wbgt_and_globe_temperature() -> None:
    sun = wbgt("2026-08-20T06:00", 38, 70, 2, 700)
    shade = wbgt("2026-08-20T06:00", 38, 70, 2, 0)
    assert sun.globe[0] > shade.globe[0] + 5
    assert sun.wbgt[0] > shade.wbgt[0]


def test_wind_cools_the_globe_in_sunshine() -> None:
    calm = wbgt("2026-07-15T09:00", 45, 25, 0.5, 950)
    windy = wbgt("2026-07-15T09:00", 45, 25, 8, 950)
    assert windy.globe[0] < calm.globe[0]


def test_humidity_raises_wbgt() -> None:
    dry = wbgt("2026-07-15T09:00", 40, 15, 3, 800)
    humid = wbgt("2026-07-15T09:00", 40, 75, 3, 800)
    assert humid.wbgt[0] > dry.wbgt[0] + 5


def test_saturated_shade_wet_bulb_is_close_to_air_temperature() -> None:
    r = wbgt("2026-01-10T22:00", 20, 100, 3, 0)
    assert r.psychrometric_wet_bulb[0] == pytest.approx(20, abs=0.3)


def test_dry_air_wet_bulb_is_far_below_air_temperature() -> None:
    r = wbgt("2026-01-10T22:00", 40, 10, 3, 0)
    assert r.psychrometric_wet_bulb[0] < 22


def test_wind_is_reduced_from_10m_to_2m() -> None:
    r = wbgt("2026-07-15T09:00", 40, 30, 5, 800)
    assert 3.5 < r.wind_2m[0] < 5
    calm = wbgt("2026-07-15T09:00", 40, 30, 0, 800)
    assert calm.wind_2m[0] == pytest.approx(0.5)  # SafeShift minimum


def test_minimum_wind_prevents_runaway_globe_temperature() -> None:
    # A real case from the 2026 data: near-calm midday on 18 August, 44.7 °C, 27% RH.
    args = ([np.datetime64("2026-08-18T09:00")], *DOHA, 44.7, 27, 0.1, 933, 1000)
    original = liljegren_wbgt(*args, min_wind_2m=0.13)
    safeshift = liljegren_wbgt(*args)
    assert original.globe[0] > 70
    assert safeshift.globe[0] < original.globe[0] - 5
    assert safeshift.wbgt[0] < original.wbgt[0]


def test_vectorised_matches_one_at_a_time() -> None:
    times = np.array(["2026-07-15T09:00", "2026-01-10T22:00", "2026-03-01T03:00"], "datetime64[s]")
    args = ([45, 16, 22], [25, 60, 50], [3, 4, 6], [950, 0, 150], [1000, 1020, 1012])
    together = liljegren_wbgt(times, *DOHA, *args)
    for i in range(3):
        alone = liljegren_wbgt(times[i : i + 1], *DOHA, *(a[i] for a in args))
        assert together.wbgt[i] == pytest.approx(alone.wbgt[0], abs=1e-9)


def test_a_typical_qatar_summer_noon_exceeds_the_stop_threshold() -> None:
    # 45 °C, 25% humidity, light wind, strong sun at noon in July.
    assert wbgt("2026-07-15T09:00", 45, 25, 3, 950).wbgt[0] > 32.1
    # A mild winter night is far below it.
    assert wbgt("2026-01-10T22:00", 16, 60, 4, 0).wbgt[0] < 20
