"""Physical range checks applied before anything is written to the database.

Out-of-range values are replaced with None (and counted) rather than silently stored.
Ranges are deliberately wide: they catch broken data, not unusual weather.
"""

from __future__ import annotations

from dataclasses import dataclass, field

VALID_RANGES: dict[str, tuple[float, float]] = {
    # weather
    "temperature_2m": (-10.0, 60.0),  # °C; Qatar record high is about 50 °C
    "relative_humidity_2m": (0.0, 100.0),  # %
    "wind_speed_10m": (0.0, 60.0),  # m/s
    "shortwave_radiation": (0.0, 1400.0),  # W/m², above the solar constant is impossible
    "direct_normal_irradiance": (0.0, 1400.0),
    "diffuse_radiation": (0.0, 1000.0),
    "surface_pressure": (900.0, 1100.0),  # hPa
    # air quality
    "dust": (0.0, 20000.0),  # µg/m³; severe dust storms reach thousands
    "pm10": (0.0, 20000.0),
    "pm2_5": (0.0, 5000.0),
    "aerosol_optical_depth": (0.0, 10.0),
    "uv_index": (0.0, 20.0),
    # station observations
    "temperature_c": (-10.0, 60.0),
    "dewpoint_c": (-40.0, 40.0),
    "wind_speed_kt": (0.0, 120.0),
}


# Forecast radiation is sometimes -1 W/m² at night: a rounding artefact meaning zero
# (seen in the Open-Meteo forecast on 6 Dec 2026). Small negatives become 0 and are
# counted as clipped; anything more negative is still rejected.
CLIP_TO_ZERO_TOLERANCE: dict[str, float] = {
    "shortwave_radiation": 5.0,
    "direct_normal_irradiance": 5.0,
    "diffuse_radiation": 5.0,
}


@dataclass
class ValidationReport:
    checked: int = 0
    rejected: int = 0
    rejected_by_column: dict[str, int] = field(default_factory=dict)
    clipped: int = 0

    def merge(self, other: ValidationReport) -> None:
        self.checked += other.checked
        self.rejected += other.rejected
        self.clipped += other.clipped
        for k, v in other.rejected_by_column.items():
            self.rejected_by_column[k] = self.rejected_by_column.get(k, 0) + v


def clean_value(column: str, value: float | None, report: ValidationReport) -> float | None:
    if value is None:
        return None
    report.checked += 1
    low, high = VALID_RANGES[column]
    if low <= value <= high:
        return value
    tolerance = CLIP_TO_ZERO_TOLERANCE.get(column)
    if tolerance is not None and -tolerance <= value < 0:
        report.clipped += 1
        return 0.0
    report.rejected += 1
    report.rejected_by_column[column] = report.rejected_by_column.get(column, 0) + 1
    return None


def clean_row(
    row: dict[str, float | None], columns: tuple[str, ...], report: ValidationReport
) -> dict[str, float | None]:
    return {c: clean_value(c, row.get(c), report) for c in columns}
