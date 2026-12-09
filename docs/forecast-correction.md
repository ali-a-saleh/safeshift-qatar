# Forecast correction (week 6)

Code: `backend/src/safeshift/ml/correction.py`. Runs after every forecast refresh (every 6 hours)
(`safeshift-ingest correct-forecasts`). Results: the site's Accuracy page and `GET /accuracy`.

## Idea

Weather models have systematic errors in particular places. Pair a year of archived forecasts
(what the model said, `weather_hourly` dataset 2) with Hamad and Doha airport observations
(what happened, `station_obs`), learn the forecast's temperature and dewpoint errors, correct
them, and recompute WBGT.

"Observed" WBGT uses the airport's measured temperature, dewpoint and wind with the
reanalysis estimate of sunshine at that point, because airports don't measure sunshine.

## Rules fixed before seeing any result

- Test period: 1 September to 30 November 2026 (Qatar dates). Training uses only hours
  before it.
- Versions compared: raw forecast; average error by hour of day; gradient boosting
  (scikit-learn `HistGradientBoostingRegressor`, one model for temperature error and one for
  dewpoint error) on the forecast's temperature, dewpoint, humidity, wind, sunshine and the
  hour of day.
- Deployed only if, on the test period, the corrected forecast misses no more stop hours
  than the raw one *and* has a lower WBGT mean absolute error.
- When deployed, decisions use the higher of raw and corrected WBGT: the correction can raise
  a warning but never lower one. That also makes it safe to apply away from Doha.

## Result (9 December 2026)

4,361 test hours (1 September to 30 November), 13,124 training hours (1 December 2025 to 31
August 2026). An earlier run that day also trained on 1 December 2026, a day after the test
period; that was fixed and the numbers barely changed.

| Version | WBGT MAE | Temperature MAE | Dewpoint MAE | Missed stop hours | Early stops |
| --- | --- | --- | --- | --- | --- |
| Raw forecast | 0.82 °C | 1.10 °C | 1.71 °C | 82 of 610 | 194 |
| Average error by hour | 1.02 °C | 1.08 °C | 1.67 °C | 45 | 255 |
| Gradient boosting | 0.90 °C | 0.91 °C | 1.68 °C | 81 | 199 |
| Higher of raw and boosting | 0.92 °C | 0.86 °C | 1.68 °C | 66 | 222 |

The correction was **not deployed**. What the numbers say:

- The model did learn its targets: temperature error fell 17% and the temperature bias went
  from −0.75 °C to near zero.
- But WBGT error isn't driven by temperature and dewpoint here. The raw forecast's WBGT is
  already 0.8–1.0 °C too high between 10:00 and 15:00, peaking with the sun, which points to
  sunshine and wind. Correcting temperature upward made WBGT hotter still.
- A forecast that runs hot by day errs on the safe side: of 610 hours that needed a stop it
  said stop for 528, take care for 77 and safe for only 5. The caution band catches most
  near-misses.
- Because the correction may never lower a warning, no correction of these inputs can fix a
  forecast that is too warm. Keeping that rule was a deliberate safety choice.

## Limits

Both airports are in Doha, a few kilometres apart, so accuracy inland is not measured. One
autumn of test data. Status is judged on WBGT alone; the summer midday ban is a calendar rule.

## Possible next steps

Model WBGT error directly (capturing sunshine and wind), choose it on a validation period
inside the training data, and judge it on a later test period not yet looked at.
