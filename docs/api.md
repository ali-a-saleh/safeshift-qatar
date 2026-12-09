# API

The backend is a FastAPI app (`backend/src/safeshift/api/`). Run it locally with

```bash
cd backend
SAFESHIFT_DATABASE_URL=... SAFESHIFT_JWT_SECRET=... uvicorn safeshift.api.main:app --reload
```

and open <http://localhost:8000/docs> for interactive documentation generated from the code.

All times are ISO 8601 with an offset. Responses use Qatar time (`+03:00`). Inputs must carry
an offset; a time without one is rejected with 422, so nobody gets an answer for the wrong hour.

## Public endpoints

| Method and path | What it returns | Errors |
| --- | --- | --- |
| `GET /health` | `{"status": "ok", "version": ...}`. The process is up; no database call. | |
| `GET /health/ready` | `{"status": "ready"}` when the database answers and the grid is loaded. | 503 |
| `GET /map/times` | Forecast hours available from now on. | |
| `GET /map/wbgt?time=` | GeoJSON `FeatureCollection` of grid points with WBGT, temperature, humidity, status and reasons. `time` defaults to the first available hour. | 404 no forecast, 422 no time zone |
| `GET /forecast?lat=&lon=` | Hourly forecast for the nearest grid point: status, reasons, WBGT, weather, dust; plus per-day counts, peak and longest safe window, and `stale` if the forecast is over 18 h old. | 422 outside Qatar |
| `GET /history?lat=&lon=&start=&end=` | Per-day max WBGT, max temperature, hours over 32.1 °C and banned hours, from reanalysis. At most 366 days. | 422 |

"Outside Qatar" means outside the coordinate box (±0.2° around the country) or more than
15 km from the nearest grid point, which is how points in the sea are rejected.

## Accounts

| Method and path | Body | Returns | Errors |
| --- | --- | --- | --- |
| `POST /auth/register` | `{"email", "password"}` (10–128 characters) | 201 `{"id", "email"}` | 409 email taken, 422 |
| `POST /auth/login` | `{"email", "password"}` | `{"access_token", "token_type": "bearer", "expires_in"}` | 401, 503 if the server has no secret |
| `GET /auth/me` | | `{"id", "email"}` | 401 |

Send the token as `Authorization: Bearer <token>`.

## Saved sites (signed in)

| Method and path | Returns | Errors |
| --- | --- | --- |
| `GET /sites` | Your sites, oldest first. | 401 |
| `POST /sites` `{"name", "lat", "lon"}` | 201 the new site. Name is trimmed, 1–80 characters. | 409 duplicate name or over 25 sites, 422 outside Qatar |
| `GET /sites/{id}` | One site. | 404 |
| `DELETE /sites/{id}` | 204. | 404 |
| `GET /sites/{id}/forecast` | Same shape as `/forecast`, for the site's location. | 404 |
| `POST /sites/{id}/calendar/reset` | The site with a new calendar code; the old feed link stops working. | 404 |

## Calendar feeds (no login)

`GET /calendar/{code}.ics` returns an iCalendar (RFC 5545) feed for one saved site: one event
per run of caution or stop hours in the forecast, named "Stop outdoor work: {site}" or "Heat
caution: {site}", with the peak WBGT and the reasons, and a reminder an hour before each stop.
Calendar apps poll it (the feed asks for every 6 hours; the response may be cached 15 minutes).
Event ids are stable across refreshes, so an updated forecast moves events instead of
duplicating them.

The code is 64 random hex characters (256 bits) made by the database for each site, so the
link works as a password: anyone holding it can read that site's warnings, nothing else. It
appears in request paths, so it can show up in server and proxy logs; resetting it is the
remedy. An unknown or malformed code returns 404.

Another user's site returns 404, the same as a site that does not exist, so ids cannot be
probed.

## Security choices

- **Passwords** are hashed with Argon2id (`argon2-cffi`). The plain password is never stored
  or logged. Emails are stored lower-case, so `Ali@x.com` and `ali@x.com` are one account.
- **Login** gives the same 401 message for an unknown email and a wrong password, and runs a
  password check against a dummy hash when the email is unknown, so response time does not
  reveal which emails are registered.
- **Tokens** are JWTs signed with HS256 using `SAFESHIFT_JWT_SECRET` (at least 32 characters,
  never committed). They expire after 24 h and carry only the user id. Each request also checks
  the user still exists, so a deleted account's token stops working.
- **No secret, no login.** If the secret is missing, login and site endpoints return 503 instead
  of signing tokens with a default key. Public endpoints keep working.
- **CORS** allows only the origins in `SAFESHIFT_CORS_ORIGINS` (default the local frontend).
- **SQL** is always parameterised.

## Tests

`backend/tests/test_api_routes.py` runs real HTTP requests through the app against a PostGIS
test database: forecast and map shapes, Qatar time, outside-Qatar rejection, history totals,
registration and login, hashing, forged and expired tokens, the missing-secret case, the site
lifecycle, the per-user limit, and that one user cannot read or delete another's sites.
Weather rows in these tests are hand-written inputs, not real data.
