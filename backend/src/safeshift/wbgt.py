"""Outdoor wet bulb globe temperature (WBGT) using the Liljegren et al. (2008) model.

    WBGT = 0.7 * Tnwb + 0.2 * Tg + 0.1 * Ta

Ta is air temperature, Tg the black-globe temperature (sun and radiant heat), and Tnwb
the natural wet-bulb temperature (evaporative cooling, i.e. humidity and wind). Tg and
Tnwb are not measured by weather models, so they are solved from heat- and mass-balance
equations for a standard globe and wick.

This is a vectorised NumPy port of the reference C code (WBGT v1.1, J. C. Liljegren,
Argonne National Laboratory), the algorithm behind OSHA's Outdoor WBGT Calculator. On
608 test cases it matches OSHA's calculator to within 0.001 °C
(tests/test_wbgt_reference.py). Changes from the original: vectorised over arrays, and
time handled as UTC datetimes. The solar-position routine (N. Larson, PNNL) is ported
unchanged.

Reference:
    Liljegren, J. C., Carhart, R. A., Lawday, P., Tschopp, S., & Sharp, R. (2008).
    Modeling the wet bulb globe temperature using standard meteorological measurements.
    Journal of Occupational and Environmental Hygiene, 5(10), 645-655.

This product includes software produced by UChicago Argonne, LLC under Contract
No. DE-AC02-06CH11357 with the Department of Energy.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]

# Physical constants (identical to the reference wbgt.h)
SOLAR_CONST = 1367.0
STEFANB = 5.6696e-8
CP = 1003.5
M_AIR = 28.97
M_H2O = 18.015
RATIO = CP * M_AIR / M_H2O
R_GAS = 8314.34
R_AIR = R_GAS / M_AIR
PR = CP / (CP + 1.25 * R_AIR)

# Wick, globe and ground properties
EMIS_WICK, ALB_WICK, D_WICK, L_WICK = 0.95, 0.4, 0.007, 0.0254
EMIS_GLOBE, ALB_GLOBE, D_GLOBE = 0.95, 0.05, 0.0508
EMIS_SFC, ALB_SFC = 0.999, 0.45

# Numerical settings
CZA_MIN = 0.00873
NORMSOLAR_MAX = 0.85
REF_HEIGHT = 2.0
MIN_SPEED = 0.13
CONVERGENCE = 0.02
MAX_ITER = 500

DEG_RAD = np.pi / 180.0
RAD_DEG = 180.0 / np.pi
J2000 = np.datetime64("2000-01-01T12:00:00", "s")


@dataclass(frozen=True)
class WBGTResult:
    wbgt: FloatArray  # outdoor WBGT, °C (NaN where the solver did not converge)
    globe: FloatArray  # black-globe temperature Tg, °C
    natural_wet_bulb: FloatArray  # natural wet-bulb temperature Tnwb, °C
    psychrometric_wet_bulb: FloatArray  # aspirated wet bulb, °C
    wind_2m: FloatArray  # wind speed used, m/s (estimated at 2 m)
    cos_zenith: FloatArray  # cosine of the solar zenith angle


# --------------------------------------------------------------------------- air properties


def esat(tk: FloatArray) -> FloatArray:
    """Saturation vapour pressure over liquid water, hPa (Buck 1981), moist-air corrected."""
    y = (tk - 273.15) / (tk - 32.18)
    return 1.004 * 6.1121 * np.exp(17.502 * y)


def dew_point(e: FloatArray) -> FloatArray:
    """Dew point, K, from vapour pressure in hPa."""
    z = np.log(e / (6.1121 * 1.004))
    return 273.15 + 240.97 * z / (17.502 - z)


def viscosity(tk: FloatArray) -> FloatArray:
    """Viscosity of air, kg/(m s)."""
    sigma, eps_kappa = 3.617, 97.0
    omega = (tk / eps_kappa - 2.9) / 0.4 * (-0.034) + 1.048
    return 2.6693e-6 * np.sqrt(M_AIR * tk) / (sigma * sigma * omega)


def thermal_cond(tk: FloatArray) -> FloatArray:
    """Thermal conductivity of air, W/(m K)."""
    return (CP + 1.25 * R_AIR) * viscosity(tk)


def diffusivity(tk: FloatArray, pair: FloatArray) -> FloatArray:
    """Diffusivity of water vapour in air, m²/s."""
    pcrit13 = (36.4 * 218.0) ** (1.0 / 3.0)
    tcrit512 = (132.0 * 647.3) ** (5.0 / 12.0)
    tcrit12 = np.sqrt(132.0 * 647.3)
    mmix = np.sqrt(1.0 / M_AIR + 1.0 / M_H2O)
    patm = pair / 1013.25
    return np.asarray(
        3.640e-4 * (tk / tcrit12) ** 2.334 * pcrit13 * tcrit512 * mmix / patm * 1e-4,
        dtype=np.float64,
    )


def evap(tk: FloatArray) -> FloatArray:
    """Heat of evaporation, J/kg."""
    return (313.15 - tk) / 30.0 * (-71100.0) + 2.4073e6


def emis_atm(tk: FloatArray, rh: FloatArray) -> FloatArray:
    """Atmospheric emissivity (Oke)."""
    return 0.575 * (rh * esat(tk)) ** 0.143


def h_sphere(tk: FloatArray, pair: FloatArray, speed: FloatArray) -> FloatArray:
    """Convective heat-transfer coefficient for the globe, W/(m² K)."""
    density = pair * 100.0 / (R_AIR * tk)
    re = np.maximum(speed, MIN_SPEED) * density * D_GLOBE / viscosity(tk)
    nu = 2.0 + 0.6 * np.sqrt(re) * PR**0.3333
    return np.asarray(nu * thermal_cond(tk) / D_GLOBE, dtype=np.float64)


def h_cylinder(tk: FloatArray, pair: FloatArray, speed: FloatArray) -> FloatArray:
    """Convective heat-transfer coefficient for the wick, W/(m² K)."""
    a, b, c = 0.56, 0.281, 0.4
    density = pair * 100.0 / (R_AIR * tk)
    re = np.maximum(speed, MIN_SPEED) * density * D_WICK / viscosity(tk)
    nu = b * re ** (1.0 - c) * PR ** (1.0 - a)
    return np.asarray(nu * thermal_cond(tk) / D_WICK, dtype=np.float64)


# --------------------------------------------------------------------------- sun


def solar_position(
    times_utc: NDArray[np.datetime64], lat: FloatArray, lon: FloatArray
) -> tuple[FloatArray, FloatArray]:
    """Solar elevation (degrees, refraction-corrected) and Earth-Sun distance (AU).

    Low-precision Astronomical Almanac formulas (N. Larson, PNNL), as in the reference.
    """
    seconds = (times_utc.astype("datetime64[s]") - J2000).astype(np.float64)
    days_j2000 = seconds / 86400.0
    ut_days = np.mod(days_j2000 + 0.5, 1.0)  # fraction of the UT day elapsed
    ut = ut_days * 24.0
    cent_j2000 = (days_j2000 - ut_days) / 36525.0  # at 0h UT of the date

    mean_anomaly = np.mod((357.528 + 0.9856003 * days_j2000) / 360.0, 1.0) * 2 * np.pi
    mean_longitude = np.mod((280.460 + 0.9856474 * days_j2000) / 360.0, 1.0) * 2 * np.pi
    mean_obliquity = (23.439 - 4.0e-7 * days_j2000) * DEG_RAD
    ecliptic_long = (
        1.915 * np.sin(mean_anomaly) + 0.020 * np.sin(2.0 * mean_anomaly)
    ) * DEG_RAD + mean_longitude
    distance = 1.00014 - 0.01671 * np.cos(mean_anomaly) - 0.00014 * np.cos(2.0 * mean_anomaly)

    ap_ra = np.arctan2(np.cos(mean_obliquity) * np.sin(ecliptic_long), np.cos(ecliptic_long))
    ap_ra = np.where(ap_ra < 0.0, ap_ra + 2 * np.pi, ap_ra)
    ap_ra = np.mod(ap_ra / (2 * np.pi), 1.0) * 24.0
    ap_dec = np.arcsin(np.sin(mean_obliquity) * np.sin(ecliptic_long))

    gmst0h = 24110.54841 + cent_j2000 * (
        8640184.812866 + cent_j2000 * (0.093104 - cent_j2000 * 6.2e-6)
    )
    gmst0h = np.mod(gmst0h / 3600.0 / 24.0, 1.0) * 24.0
    lmst = np.mod((gmst0h + ut * 1.00273790934 + lon / 15.0) / 24.0, 1.0) * 24.0

    local_ha = lmst - ap_ra
    local_ha = np.where(local_ha < -12.0, local_ha + 24.0, local_ha)
    local_ha = np.where(local_ha > 12.0, local_ha - 24.0, local_ha)
    local_ha = local_ha / 24.0 * 2 * np.pi

    lat_r = lat * DEG_RAD
    altitude = np.arcsin(
        np.sin(ap_dec) * np.sin(lat_r) + np.cos(ap_dec) * np.cos(local_ha) * np.cos(lat_r)
    )
    tan_alt = np.where(np.abs(altitude) < 1.57079615, np.tan(altitude), 6.0e6)
    alt_deg = altitude * RAD_DEG

    pressure, temp = 1013.25, 15.0
    low = (0.1594 + alt_deg * (0.0196 + 0.00002 * alt_deg)) * pressure
    low = low / ((1.0 + alt_deg * (0.505 + 0.0845 * alt_deg)) * (273.0 + temp))
    high = 0.00452 * (pressure / (273.0 + temp)) / tan_alt
    refraction = np.where(alt_deg < 19.225, low, high)
    refraction = np.where((alt_deg < -1.0) | (tan_alt == 6.0e6), 0.0, refraction)
    return alt_deg + refraction, distance


def solar_parameters(
    times_utc: NDArray[np.datetime64], lat: FloatArray, lon: FloatArray, solar: FloatArray
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Cosine of zenith angle, bounded solar irradiance, and direct-beam fraction."""
    elevation, distance = solar_position(times_utc, lat, lon)
    cza = np.cos((90.0 - elevation) * DEG_RAD)
    toasolar = SOLAR_CONST * np.maximum(0.0, cza) / (distance * distance)
    toasolar = np.where(cza < CZA_MIN, 0.0, toasolar)
    day = toasolar > 0.0
    safe_toa = np.where(day, toasolar, 1.0)
    normsolar = np.minimum(solar / safe_toa, NORMSOLAR_MAX)
    solar_adj = np.where(day, normsolar * toasolar, solar)
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        fdir = np.exp(3.0 - 1.34 * normsolar - 1.65 / normsolar)
    fdir = np.clip(np.nan_to_num(fdir, nan=0.0), 0.0, 0.9)
    fdir = np.where(day & (normsolar > 0.0), fdir, 0.0)
    return cza, solar_adj, fdir


# --------------------------------------------------------------------------- wind


_RURAL_EXP = np.array([0.07, 0.07, 0.10, 0.15, 0.35, 0.55])
_URBAN_EXP = np.array([0.15, 0.15, 0.20, 0.25, 0.30, 0.30])
_STABILITY = np.array(
    [
        [1, 1, 2, 4, 0, 5, 6, 0],
        [1, 2, 3, 4, 0, 5, 6, 0],
        [2, 2, 3, 4, 0, 4, 4, 0],
        [3, 3, 4, 4, 0, 0, 0, 0],
        [3, 4, 4, 4, 0, 0, 0, 0],
        [0, 0, 0, 0, 0, 0, 0, 0],
    ]
)


def stability_class(
    daytime: NDArray[np.bool_], speed: FloatArray, solar: FloatArray, dt: FloatArray
) -> NDArray[np.int64]:
    """Pasquill stability class 1-6 by the solar radiation / delta-T method (EPA)."""
    j_day = np.select([solar >= 925.0, solar >= 675.0, solar >= 175.0], [0, 1, 2], default=3)
    i_day = np.select(
        [speed >= 6.0, speed >= 5.0, speed >= 3.0, speed >= 2.0], [4, 3, 2, 1], default=0
    )
    j_night = np.where(dt >= 0.0, 6, 5)
    i_night = np.select([speed >= 2.5, speed >= 2.0], [2, 1], default=0)
    i = np.where(daytime, i_day, i_night)
    j = np.where(daytime, j_day, j_night)
    return np.asarray(_STABILITY[i, j], dtype=np.int64)


def wind_at_2m(
    speed: FloatArray, height: float, stab: NDArray[np.int64], urban: bool
) -> FloatArray:
    """Estimate 2 m wind from wind at `height` with a stability-dependent power law."""
    exponents = (_URBAN_EXP if urban else _RURAL_EXP)[stab - 1]
    return np.maximum(speed * (REF_HEIGHT / height) ** exponents, MIN_SPEED)


# --------------------------------------------------------------------------- solvers


def _iterate(
    step: Callable[[FloatArray], FloatArray],
    first_guess: FloatArray,
) -> FloatArray:
    """Damped fixed-point iteration, element by element, exactly as the reference does.

    Each element stops when |new - prev| < CONVERGENCE and returns `new`; elements that
    never converge within MAX_ITER become NaN.
    """
    prev = first_guess.copy()
    result = np.full_like(prev, np.nan)
    active = np.isfinite(prev)
    for _ in range(MAX_ITER):
        if not active.any():
            break
        new = step(prev)
        done = active & (np.abs(new - prev) < CONVERGENCE)
        result[done] = new[done]
        active &= ~done
        prev = np.where(active, 0.9 * prev + 0.1 * new, prev)
    return result


def globe_temperature(
    tk: FloatArray, rh: FloatArray, pair: FloatArray, speed: FloatArray,
    solar: FloatArray, fdir: FloatArray, cza: FloatArray,
) -> FloatArray:  # fmt: skip
    """Black-globe temperature, K."""
    tsfc = tk
    longwave = 0.5 * (emis_atm(tk, rh) * tk**4 + EMIS_SFC * tsfc**4)
    with np.errstate(divide="ignore", invalid="ignore"):
        direct = np.where(fdir > 0.0, fdir * (1.0 / (2.0 * cza) - 1.0), 0.0)
    shortwave = solar / (2.0 * STEFANB * EMIS_GLOBE) * (1.0 - ALB_GLOBE) * (direct + 1.0 + ALB_SFC)

    def step(tg: FloatArray) -> FloatArray:
        tref = 0.5 * (tg + tk)
        h = h_sphere(tref, pair, speed)
        inner = longwave - h / (STEFANB * EMIS_GLOBE) * (tg - tk) + shortwave
        with np.errstate(invalid="ignore"):
            return np.power(inner, 0.25)

    return _iterate(step, tk)


def wet_bulb_temperature(
    tk: FloatArray, rh: FloatArray, pair: FloatArray, speed: FloatArray,
    solar: FloatArray, fdir: FloatArray, cza: FloatArray, radiative: bool,
) -> FloatArray:  # fmt: skip
    """Natural (radiative=True) or psychrometric (False) wet-bulb temperature, K."""
    tsfc = tk
    eair = rh * esat(tk)
    sza = np.arccos(np.clip(cza, -1.0, 1.0))
    with np.errstate(invalid="ignore", over="ignore"):
        beam = np.where(fdir > 0.0, fdir * (np.tan(sza) / np.pi + 0.25 * D_WICK / L_WICK), 0.0)
    solar_term = (
        (1.0 - ALB_WICK) * solar * ((1.0 - fdir) * (1.0 + 0.25 * D_WICK / L_WICK) + beam + ALB_SFC)
    )
    longwave_env = 0.5 * (emis_atm(tk, rh) * tk**4 + EMIS_SFC * tsfc**4)

    def step(twb: FloatArray) -> FloatArray:
        tref = 0.5 * (twb + tk)
        h = h_cylinder(tref, pair, speed)
        fatm = STEFANB * EMIS_WICK * (longwave_env - twb**4) + solar_term
        ewick = esat(twb)
        density = pair * 100.0 / (R_AIR * tref)
        sc = viscosity(tref) / (density * diffusivity(tref, pair))
        new = tk - evap(tref) / RATIO * (ewick - eair) / (pair - ewick) * (PR / sc) ** 0.56
        return new + (fatm / h if radiative else 0.0)

    return _iterate(step, dew_point(eair))


# --------------------------------------------------------------------------- public API


def liljegren_wbgt(
    times_utc: ArrayLike,
    lat: ArrayLike,
    lon: ArrayLike,
    air_temperature_c: ArrayLike,
    relative_humidity_pct: ArrayLike,
    wind_speed_ms: ArrayLike,
    solar_wm2: ArrayLike,
    pressure_hpa: ArrayLike,
    *,
    wind_height_m: float = 10.0,
    averaging_minutes: float = 60.0,
    vertical_dt: float = -0.052,
    urban: bool = False,
    min_wind_2m: float = 0.5,
) -> WBGTResult:
    """Outdoor WBGT for arrays of hourly weather.

    times_utc: end of each averaging period, as UTC datetimes. Open-Meteo hourly radiation
        is the mean over the preceding hour, so the sun is placed at the middle of that
        hour (averaging_minutes / 2 earlier), exactly as the reference code does.
    wind_speed_ms: wind at wind_height_m metres (10 m for weather models); it is reduced
        to the 2 m height of a WBGT instrument using the atmospheric stability class.
    vertical_dt: night-time temperature difference used for the stability class.
        Weather models do not provide it; -0.052 °C (standard lapse over 8 m) is a common
        choice and only affects night-time wind estimates.
    min_wind_2m: lower limit on the 2 m wind, m/s. The original model uses 0.13 m/s, which
        lets the globe heat to 70+ °C when a weather model reports near-calm air, giving
        unrealistically high WBGT. SafeShift uses 0.5 m/s, as in Spangler et al. (2022,
        Scientific Data, US county heat metrics); Lemke & Kjellstrom (2012) argue for 1 m/s
        for working people. Pass 0.13 to reproduce the original model exactly.
    """
    t = np.atleast_1d(np.asarray(times_utc, dtype="datetime64[s]"))
    shape = t.shape

    def arr(x: ArrayLike) -> FloatArray:
        return np.broadcast_to(np.asarray(x, dtype=np.float64), shape).astype(np.float64)

    lat_a, lon_a = arr(lat), arr(lon)
    ta, rh_pct, speed = arr(air_temperature_c), arr(relative_humidity_pct), arr(wind_speed_ms)
    solar, pair = arr(solar_wm2), arr(pressure_hpa)

    centre: NDArray[np.datetime64] = t - np.timedelta64(int(round(averaging_minutes * 30)), "s")  # type: ignore[assignment]
    cza, solar_adj, fdir = solar_parameters(centre, lat_a, lon_a, solar)

    if wind_height_m != REF_HEIGHT:
        stab = stability_class(cza > 0.0, speed, solar_adj, np.full(shape, vertical_dt))
        speed2 = wind_at_2m(speed, wind_height_m, stab, urban)
    else:
        speed2 = speed
    speed2 = np.maximum(speed2, min_wind_2m)

    tk = ta + 273.15
    rh = 0.01 * rh_pct
    tg = globe_temperature(tk, rh, pair, speed2, solar_adj, fdir, cza) - 273.15
    tnwb = wet_bulb_temperature(tk, rh, pair, speed2, solar_adj, fdir, cza, True) - 273.15
    tpsy = wet_bulb_temperature(tk, rh, pair, speed2, solar_adj, fdir, cza, False) - 273.15
    wbgt = 0.1 * ta + 0.2 * tg + 0.7 * tnwb  # NaN propagates if a solver failed
    return WBGTResult(wbgt, tg, tnwb, tpsy, speed2, cza)
