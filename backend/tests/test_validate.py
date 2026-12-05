from safeshift.ingest.validate import ValidationReport, clean_row, clean_value


def test_small_negative_radiation_becomes_zero() -> None:
    report = ValidationReport()
    assert clean_value("shortwave_radiation", -1.0, report) == 0.0
    assert report.clipped == 1 and report.rejected == 0


def test_large_negative_radiation_is_rejected() -> None:
    report = ValidationReport()
    assert clean_value("shortwave_radiation", -50.0, report) is None
    assert report.rejected == 1


def test_negative_temperature_is_not_clipped() -> None:
    report = ValidationReport()
    assert clean_value("temperature_2m", -1.0, report) == -1.0
    assert clean_value("temperature_2m", -20.0, report) is None
    assert report.clipped == 0


def test_clean_row_keeps_missing_as_none() -> None:
    report = ValidationReport()
    row = clean_row({"dust": None, "pm10": 80.0}, ("dust", "pm10"), report)
    assert row == {"dust": None, "pm10": 80.0}
    assert report.checked == 1
