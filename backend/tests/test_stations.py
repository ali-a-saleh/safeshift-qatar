from datetime import UTC, datetime

from safeshift.ingest.stations import parse_iem_csv
from safeshift.ingest.validate import ValidationReport

# Hand-written test input in IEM's 'onlycomma' format (not real observations).
SAMPLE = """station,valid,tmpc,dwpc,sknt
OTHH,2026-07-15 11:00,39.00,20.00,10.00
OTBD,2026-07-15 10:30,38.00,M,8.00
OTBD,2026-07-15 11:00,39.00,21.00,9.00
OTHH,2026-07-15 12:00,M,M,M
OTHH,2026-07-15 13:00,99.00,20.00,5.00
"""


def test_parse_keeps_one_report_per_hour_and_validates() -> None:
    report = ValidationReport()
    rows = parse_iem_csv(SAMPLE, report)
    by_key = {(r["station_id"], r["ts"].hour): r for r in rows}

    # OTBD 10:30 and 11:00 both round to 11:00; the exact :00 report wins.
    assert by_key[("OTBD", 11)]["dewpoint_c"] == 21.0
    # A report with every value missing is dropped.
    assert ("OTHH", 12) not in by_key
    # 99 °C is impossible: stored as None and counted.
    assert by_key[("OTHH", 13)]["temperature_c"] is None
    assert report.rejected == 1
    assert by_key[("OTHH", 11)]["ts"] == datetime(2026, 7, 15, 11, tzinfo=UTC)
