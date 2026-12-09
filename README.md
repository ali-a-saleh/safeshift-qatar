# SafeShift Qatar

**When can your crew work outside?** Hour-by-hour heat-stress forecasts for every work site
in Qatar, checked against Qatar's heat-stress law.

**Live: https://safeshift-qatar.vercel.app** · API docs: https://safeshift-api.onrender.com/docs

![SafeShift Qatar](https://safeshift-qatar.vercel.app/opengraph-image)

## The problem

Qatar's Ministerial Decision No. 17 of 2021 stops outdoor work from 10:00 to 15:30 between
1 June and 15 September, and at any time of year when the wet bulb globe temperature (WBGT)
at a site goes above 32.1 °C. WBGT is mostly humidity, not air temperature, so a humid
morning can cross the limit when a dry afternoon doesn't. Supervisors usually find out on
the day. SafeShift forecasts it for any point in Qatar, about a week ahead, so shifts can be
planned around the dangerous hours.

## What it does

- **Map.** A smooth WBGT field over Qatar, blended from 131 forecast points and clipped to
  the coastline, with the 32.1 °C edge traced in ink. A heat strip along the bottom plays the
  forecast hour by hour.
- **Site planner.** For any location: a plain verdict for the day ("Work 05:00–10:00. Stop
  10:00–15:30."), a 24-hour safe / caution / stop ribbon for each day, the WBGT curve against
  the limits, and every hour's reasons.
- **Saved sites and alerts.** Accounts, saved sites with today's ribbon for each, and a
  private calendar feed per site: caution and stop periods appear in the phone's calendar,
  with a reminder an hour before each stop.
- **Accuracy.** Every refresh, the forecast is checked against Hamad and Doha airport
  observations, and a machine-learning correction is tested before it may be used. The
  results are published, including when the correction loses.
- **Assistant.** Questions in Arabic or English, answered by Google Gemini only from
  SafeShift's own forecasts, rules and accuracy data through tool calls.

## Architecture

```mermaid
flowchart LR
  subgraph sources[Data sources]
    OM[Open-Meteo forecast,\nreanalysis, CAMS dust]
    IEM[Airport observations\nMETAR via IEM]
  end
  GA[GitHub Actions\nrefresh every 6 h]
  DB[(Neon PostgreSQL\n+ PostGIS)]
  ML[Correction model\nscikit-learn]
  API[FastAPI on Render\nWBGT + rules engine\nauth, sites, calendar]
  LLM[Gemini\ntool calling]
  WEB[Next.js on Vercel\nmap, planner, accuracy, chat]
  OM --> GA
  IEM --> GA
  GA -->|validate, compute WBGT| DB
  GA --> ML --> DB
  DB --> API
  API <--> LLM
  API --> WEB
```

| Part | What it is | Notes |
| --- | --- | --- |
| Ingestion | Python, `backend/src/safeshift/ingest` | Retries, validation, resumable backfills; a year of hourly history plus the live forecast |
| WBGT | Liljegren et al. (2008) model, `wbgt.py` | Matches OSHA's reference calculator within 0.001 °C on 608 cases |
| Rules | `rules.py` | The midday ban, the 32.1 °C limit, a 30.1–32.1 °C caution band, missing data never "safe" |
| API | FastAPI, SQLAlchemy Core, PostGIS | JWT + Argon2id auth, per-user sites, OpenAPI-typed |
| Website | Next.js 16, TypeScript, Tailwind, MapLibre | API types generated from the backend's OpenAPI; CI fails if they drift |
| Correction | scikit-learn gradient boosting | Trained on hours before a fixed test period; deploy rule set in advance |
| Assistant | Gemini Flash-Lite, Interactions API | Four tools over the database; reply language decided by the server |

## Results

- **WBGT engine:** agrees with OSHA's calculator to within 0.001 °C on 608 test cases
  ([docs/wbgt.md](docs/wbgt.md)).
- **Forecast accuracy** (Doha airports, 1 Sep–30 Nov 2026, 4,361 hours): WBGT off by
  0.82 °C on average; status matched 85% of hours. Of 610 hours that needed a stop, the
  forecast said stop for 528, caution for 77 and safe for 5
  ([live page](https://safeshift-qatar.vercel.app/accuracy)).
- **ML correction: not deployed.** It cut temperature error by 17%, but WBGT error comes
  mostly from sunshine and wind, and the raw forecast already runs warm by day, the safe
  direction. The deployment rule, fixed before any results, kept it out
  ([docs/forecast-correction.md](docs/forecast-correction.md)).
- **Tests:** 142 backend (unit + PostGIS integration) and 53 website tests in CI on every
  push, plus lint, strict type checks and a Docker build.

## Limits

- A **planning forecast** for an 11 km grid, not the on-site measurement the law expects.
- Accuracy is measured only at two airports, both in Doha. Inland accuracy is unknown.
- Free hosting: the API sleeps when idle and takes about a minute to wake (the map is served
  from the website's cache meanwhile). The assistant uses Gemini's free tier.

## What I'd do next

- Model WBGT error directly (sunshine and wind), choose it on a validation period, and judge
  it on a later test period not yet looked at.
- Add on-site WBGT sensor readings where a company has them, to measure accuracy inland.
- Push alerts by SMS or WhatsApp for crews without smartphone calendars.

## Running it locally

```bash
cp .env.example .env          # set SAFESHIFT_JWT_SECRET for login
docker compose up --build     # API at http://localhost:8000/docs

cd web
cp .env.example .env.local
npm install
npm run dev                   # website at http://localhost:3000
```

Tests: `cd backend && pip install -e ".[dev,ml]" && pytest` (needs a PostGIS database in
`SAFESHIFT_TEST_DATABASE_URL`), and `cd web && npm test`.

## Documentation

| Topic | |
| --- | --- |
| Data sources and licences | [docs/data-sources.md](docs/data-sources.md) |
| Data pipeline and schema | [docs/pipeline.md](docs/pipeline.md) |
| WBGT model and validation | [docs/wbgt.md](docs/wbgt.md) |
| Rules engine (with exercises) | [docs/rules.md](docs/rules.md) |
| API, auth and calendar feeds | [docs/api.md](docs/api.md) |
| Website | [docs/frontend.md](docs/frontend.md) |
| Forecast correction | [docs/forecast-correction.md](docs/forecast-correction.md) |
| Assistant | [docs/assistant.md](docs/assistant.md) |
| Deployment | [docs/deployment.md](docs/deployment.md) |

## Author

Ali Saleh, B.S. Computer Science (Data Science), Qatar University.
[github.com/ali-a-saleh](https://github.com/ali-a-saleh)

## Licence

MIT. Weather data © Open-Meteo (CC BY 4.0). Map data © OpenStreetMap contributors (ODbL),
via OpenFreeMap and geoBoundaries.
