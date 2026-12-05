# Data sources

Week 1 verification, run on 5 December 2026 against Doha (25.29 N, 51.53 E).
Every value below came from a live request; nothing is estimated.

| Source | Endpoint | Result | Notes |
| --- | --- | --- | --- |
| Open-Meteo forecast | `api.open-meteo.com/v1/forecast` | OK: 168 hourly values for 7 days | Temperature, humidity, wind, shortwave radiation all present |
| Open-Meteo archive (ERA5) | `archive-api.open-meteo.com/v1/archive` | OK: 24 hours for 15 July 2026 | Includes direct and diffuse radiation and wet-bulb temperature. Midday air temperature was about 41-42 °C |
| Open-Meteo historical forecast | `historical-forecast-api.open-meteo.com/v1/forecast` | OK: 24 hours for 15 July 2026 | Gives the archived forecast, so forecast error can be measured against observations |
| Open-Meteo air quality (CAMS) | `air-quality-api.open-meteo.com/v1/air-quality` | OK: 5-day forecast and July 2026 history | Dust, PM10, PM2.5, aerosol optical depth, UV index |
| Open-Meteo multi-point | same, comma-separated coordinates | OK: 3 locations in one request | Lets the whole Qatar grid load in a few requests |
| METAR (NOAA Aviation Weather Center) | `aviationweather.gov/api/data/metar` | OK: OTHH hourly, OTBD half-hourly | Ground-truth temperature, dew point and wind |
| Qatar Open Data Portal | `data.gov.qa/api/explore/v2.1` | OK: 2,279 datasets | Includes monthly weather data for Doha International Airport and labour statistics |
| WAQI | `api.waqi.info` | OK, token stored as the `WAQI_TOKEN` Actions secret | On 6 Dec 2026 the nearest active station to central Doha was Ruwais (UAE), so WAQI is not a reliable Doha source yet |
| Iowa Environmental Mesonet (IEM) | `mesonet.agron.iastate.edu/cgi-bin/request/asos.py` | OK: hourly OTHH history for July 2026 | Historical airport observations; ground truth for the week 6 accuracy test |
| geoBoundaries (Qatar ADM0) | `geoboundaries.org` | OK: stored in `backend/data/` | Country outline from OpenStreetMap; keeps grid points on land and the coast |

## Licences

- Open-Meteo: free for non-commercial use, attribution required (CC BY 4.0 data).
- NOAA Aviation Weather Center: US government public data.
- Qatar Open Data Portal: CC BY 4.0.
- Qatar boundary: © OpenStreetMap contributors, via geoBoundaries (Runfola et al. 2020), ODbL 1.0.
- IEM: free public archive from Iowa State University.

SafeShift is a non-commercial portfolio project. A commercial version would need a paid
Open-Meteo plan or direct Copernicus/ECMWF data.

## Not available

There is no public source for live road traffic, worker locations, or on-site WBGT
sensor readings in Qatar. SafeShift does not depend on any of them.

## Re-running the check

```bash
cd backend
pip install -e .
python -m safeshift.ingest.check_sources
```

The `Data source check` workflow runs the same script weekly on GitHub Actions.
