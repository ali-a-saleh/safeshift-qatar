"""Forecast grid over Qatar.

A regular lat/lon grid clipped to a simple bounding box of the peninsula. Points over
the sea are filtered out later with a proper land polygon in PostGIS (week 2).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")

# Approximate bounding box of mainland Qatar (degrees).
QATAR_BBOX = (24.40, 50.70, 26.20, 51.70)  # (south, west, north, east)


@dataclass(frozen=True)
class GridPoint:
    id: str
    lat: float
    lon: float


def qatar_grid(step_deg: float = 0.1) -> list[GridPoint]:
    """Return grid points covering the Qatar bounding box at the given spacing."""
    if not 0.01 <= step_deg <= 1.0:
        raise ValueError("step_deg must be between 0.01 and 1.0")
    south, west, north, east = QATAR_BBOX
    points: list[GridPoint] = []
    # floor with a small tolerance so float error never adds a point past the edge
    n_lat = math.floor((north - south) / step_deg + 1e-9) + 1
    n_lon = math.floor((east - west) / step_deg + 1e-9) + 1
    for i in range(n_lat):
        lat = round(south + i * step_deg, 4)
        for j in range(n_lon):
            lon = round(west + j * step_deg, 4)
            points.append(GridPoint(id=f"{lat:.2f}_{lon:.2f}", lat=lat, lon=lon))
    return points


def chunked[T](points: list[T], size: int) -> list[list[T]]:
    """Split points into batches; Open-Meteo accepts many coordinates per request."""
    if size < 1:
        raise ValueError("size must be positive")
    return [points[i : i + size] for i in range(0, len(points), size)]
