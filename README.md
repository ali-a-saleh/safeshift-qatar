# SafeShift Qatar

Heat-stress and dust forecasting for outdoor work in Qatar.

**Live site: https://safeshift-qatar.vercel.app** (API: https://safeshift-api.onrender.com/docs)

Qatar's Ministerial Decision No. 17 of 2021 bans outdoor work from 10:00 to 15:30 between
1 June and 15 September, and requires work to stop whenever the wet-bulb globe temperature
(WBGT) at a site exceeds 32.1 °C. Supervisors usually find out on the day. SafeShift
forecasts WBGT and dust for any site in Qatar up to 5 days ahead, so shifts can be planned
around the dangerous hours.

> **Status: in development (week 7 of 8 done).** A year of hourly weather, dust and
> airport observations for all of Qatar is in PostGIS, with WBGT computed for every hour and
> refreshed every 6 hours. The WBGT model matches OSHA's calculator to within 0.001 °C. A FastAPI
> backend serves the map, forecasts, history, accounts and saved sites, and a Next.js site shows
> the risk map and an hour-by-hour site planner. Both are deployed (see
> [docs/deployment.md](docs/deployment.md)). An airport-calibrated ML correction is tested at
> every refresh and published on the Accuracy page ([docs/forecast-correction.md](docs/forecast-correction.md)),
> and an Arabic/English assistant answers from SafeShift's own data ([docs/assistant.md](docs/assistant.md)).

## Planned features

- Risk map of Qatar coloured by forecast WBGT and dust level, hour by hour
- Site planner: an hourly safe / caution / stop timeline for each saved work site, with the
  summer midday ban shaded in
- WBGT engine based on the published Liljegren model, tested against reference values
- ML correction of forecast error, with a public accuracy page backtested against
  Hamad International Airport observations
- Bilingual (English and Arabic) assistant that answers only from the platform's own data

## Important limitation

SafeShift produces a **planning forecast**, not a legal WBGT measurement. The law expects
measurements at the site. Forecast error will be published on the accuracy page once the
backtest exists.

## Architecture

```
Open-Meteo, METAR, WAQI, Open Data Portal
        │
  Ingestion jobs (Python, scheduled)
        │
  PostgreSQL + PostGIS  ◄──  ML correction model
        │
  FastAPI backend (REST, auth, WBGT and rule engine)  ◄──  AI assistant (tool calling)
        │
  Next.js web app (map, site planner, accuracy page, chat)
```

## Tech stack

Python 3.12, FastAPI, Pydantic, httpx, PostgreSQL 16 + PostGIS, scikit-learn / LightGBM,
Next.js + TypeScript + Tailwind + MapLibre, Docker, GitHub Actions.

## Running locally

```bash
cp .env.example .env          # set SAFESHIFT_JWT_SECRET for login
docker compose up --build
# API: http://localhost:8000/docs

cd web
cp .env.example .env.local
npm install
npm run dev
# Website: http://localhost:3000
```

Backend only, without Docker:

```bash
cd backend
pip install -e ".[dev]"
pytest
uvicorn safeshift.api.main:app --reload
```

## Heat stress (WBGT)

See [docs/wbgt.md](docs/wbgt.md): what WBGT is, how it is calculated, how it was
validated, and what a year of data shows.

## Work rules and site planning

See [docs/rules.md](docs/rules.md): Qatar's midday ban and 32.1 °C WBGT limit as code,
and the site planner that applies them to the forecast.

## Data pipeline

See [docs/pipeline.md](docs/pipeline.md) for the schema, the grid and how data is loaded.

## Website

See [docs/frontend.md](docs/frontend.md): the risk map, the site planner, accounts, and how
the site stays in step with the API.

## API

See [docs/api.md](docs/api.md): map, forecast, history, accounts and saved sites. Run the
backend and open `/docs` for interactive documentation.

## Data

See [docs/data-sources.md](docs/data-sources.md) for every source, its licence and the
week 1 verification results.

## Roadmap

| Week | Goal |
| --- | --- |
| 1 | Verify data access; repo, Docker Compose, CI ✅ |
| 2 | Ingestion pipeline and database schema ✅ |
| 3 | WBGT engine and rules engine ✅ |
| 4 | FastAPI endpoints and auth ✅ |
| 5 | Next.js map and site planner ✅ |
| 6 | ML bias correction and accuracy page ✅ |
| 7 | Grounded bilingual assistant ✅ |
| 8 | Alerts, polish, write-up |

## Author

Ali Saleh, B.S. Computer Science (Data Science), Qatar University.

## Licence

MIT. Weather data © Open-Meteo (CC BY 4.0). Qatar boundary © OpenStreetMap contributors (ODbL).
