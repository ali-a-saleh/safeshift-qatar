"""SafeShift's WBGT must reproduce OSHA's reference calculator.

tests/data/wbgt_osha_reference.csv was generated on 6 December 2026 by calling the
`calc_wbgt` JavaScript function on OSHA's Outdoor WBGT Calculator page
(https://www.osha.gov/heat-exposure/wbgt-calculator), a port of Liljegren's Argonne code,
for 608 input sets: 600 fixed-seed random Qatar-range conditions plus 8 hand-picked cases.
Inputs are test values, not observations. Each row holds OSHA's outputs for two settings:

  osha_*  OSHA's own settings: wind measured at 2 m, no time averaging
  ss_*    SafeShift's settings: 10 m model wind reduced to 2 m (rural), 60-minute averaging

Both use the original model's 0.13 m/s minimum wind. SafeShift's production default of
0.5 m/s is tested separately in test_wbgt.py.
"""

import csv
from pathlib import Path

import numpy as np
import pytest

from safeshift.wbgt import liljegren_wbgt

DATA = Path(__file__).parent / "data" / "wbgt_osha_reference.csv"
TOLERANCE_C = 1e-3


@pytest.fixture(scope="module")
def ref() -> dict[str, np.ndarray]:
    with DATA.open() as f:
        rows = list(csv.DictReader(f))
    cols = {k: np.array([float(r[k]) for r in rows]) for k in rows[0]}
    cols["time"] = np.array(
        [
            f"{r['year']}-{int(r['month']):02d}-{int(r['day']):02d}T{int(r['hour']):02d}:00"
            for r in rows
        ],
        dtype="datetime64[s]",
    )
    return cols


def _inputs(ref: dict[str, np.ndarray]) -> tuple[np.ndarray, ...]:
    return (
        ref["time"], ref["lat"], ref["lon"], ref["tair"], ref["rh"], ref["speed"],
        ref["solar"], ref["pres"],
    )  # fmt: skip


def test_reference_file_is_complete(ref: dict[str, np.ndarray]) -> None:
    assert len(ref["time"]) == 608


@pytest.mark.parametrize("part", ["wbgt", "tg", "tnwb"])
def test_matches_osha_with_osha_settings(ref: dict[str, np.ndarray], part: str) -> None:
    r = liljegren_wbgt(
        *_inputs(ref), wind_height_m=2.0, averaging_minutes=0, vertical_dt=0.0, urban=True,
        min_wind_2m=0.13,
    )  # fmt: skip
    ours = {"wbgt": r.wbgt, "tg": r.globe, "tnwb": r.natural_wet_bulb}[part]
    assert np.max(np.abs(ours - ref[f"osha_{part}"])) < TOLERANCE_C


@pytest.mark.parametrize("part", ["wbgt", "tg", "tnwb"])
def test_matches_osha_with_safeshift_settings(ref: dict[str, np.ndarray], part: str) -> None:
    r = liljegren_wbgt(*_inputs(ref), min_wind_2m=0.13)  # the original model's minimum
    ours = {"wbgt": r.wbgt, "tg": r.globe, "tnwb": r.natural_wet_bulb}[part]
    assert np.max(np.abs(ours - ref[f"ss_{part}"])) < TOLERANCE_C
