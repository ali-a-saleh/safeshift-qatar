# Website

The website is in `web/`. It is a Next.js 16 app (App Router, TypeScript, Tailwind) that
talks to the API from the browser. Every page is prerendered as static HTML; the data is
fetched once the page is open.

```bash
cd web
cp .env.example .env.local   # NEXT_PUBLIC_API_URL, default http://localhost:8000
npm install
npm run dev                  # http://localhost:3000
```

The API must be running and its `SAFESHIFT_CORS_ORIGINS` must include the site's address.

## Pages

| Path | What it does |
| --- | --- |
| `/` | Map of Qatar. A smooth WBGT field blended from the forecast grid (inverse-distance weighting over the 4 nearest points, clipped to the coastline), with the 32.1 °C edge traced. A heat strip plays the forecast hour by hour; a panel gives the country-wide verdict. Clicking anywhere offers "Plan work here". |
| `/plan?lat=&lon=` | Site planner: a plain verdict per day, a 24-hour status ribbon for each day, the WBGT curve against 30.1 and 32.1 °C, and every hour with its reasons. Warns when the forecast is over 18 hours old. Signed-in users can save the location. |
| `/sites` | Saved sites: today's ribbon for each, the next warning across all sites, and a calendar feed per site (subscribe on the device, add to Google Calendar, copy, or reset the link). |
| `/accuracy` | The latest backtest against airport observations and the correction model's result. |
| `/assistant` | Arabic/English questions answered from SafeShift's data. |
| `/about` | How the forecast and rules work, and the limits. |
| `/login` | Log in or create an account. |

Also: a link-preview image (`opengraph-image.tsx`), a page-not-found page, and short
navigation labels on phones.

Times are always shown in **Qatar time**, whatever the viewer's own time zone, because the
midday ban is defined in Qatar time. Status is always written as a word as well as a colour,
so it does not depend on colour vision.

## Code layout

```
web/src/
  app/                 routes: page.tsx (map), plan/, sites/, login/, layout.tsx
  components/
    map-view.tsx       MapLibre map, time slider, selection panel
    map-loader.tsx     loads the map only in the browser (it needs WebGL and window)
    planner.tsx        location picker, forecast loading, save-site form
    forecast.tsx       day cards, hourly SVG chart, hourly table, stale warning
    sites.tsx, login-form.tsx, header.tsx, status.tsx
  lib/
    api.ts             typed fetch client and ApiError
    api-types.ts       generated from openapi.json (do not edit)
    auth.tsx           login state (token in localStorage)
    format.ts          Qatar-time formatting, status colours, reason wording
```

## Keeping the site and the API in step

The API describes itself in OpenAPI. `web/openapi.json` is a copy of that description and
`src/lib/api-types.ts` is generated from it, so the TypeScript compiler knows every response
shape. If the backend changes a field, the site stops compiling until it is updated.

```bash
cd backend && python -m safeshift.api.openapi_export > ../web/openapi.json
cd ../web && npm run gen:api
```

CI checks both steps: the backend job fails if `openapi.json` is out of date, and the web job
fails if `api-types.ts` doesn't match it.

## Map details

- **Basemap:** [OpenFreeMap](https://openfreemap.org) "Positron" vector style, free and with
  no API key (map data © OpenStreetMap contributors). Set `NEXT_PUBLIC_BASEMAP_STYLE` to use
  another MapLibre style.
- **MapLibre 6** draws in a Web Worker loaded from a separate file. `npm run dev` and
  `npm run build` copy it to `public/maplibre/` first (`scripts/copy-maplibre-worker.mjs`).
- Each hour's layer is fetched once and cached, so moving the slider back is instant.
- MapLibre adds `position: relative` to its container, so the container fills an absolutely
  positioned wrapper rather than being positioned itself. Without that the map has zero height.

## Login

`POST /auth/login` returns a token that the site keeps in `localStorage` with its expiry, and
sends as `Authorization: Bearer …`. On load the site checks the token with `/auth/me` and
drops it if the server rejects it (for example after the account is deleted).

Trade-off: any script running on the page could read a token in `localStorage`. The site loads
no third-party scripts, which limits that risk. An httpOnly cookie would be safer, but needs
the site and the API on the same domain; that is a candidate change when it is deployed.

After login the site only follows a `?next=` path on this site, so a crafted link cannot send
someone to another website.

## Tests

```bash
npm test          # Vitest + Testing Library, 26 tests
npm run lint
npm run typecheck
npm run build
```

Tests run in the New York time zone to prove times are still shown in Qatar time. They cover
time and window formatting, the API client (token header, error messages, network failure),
the forecast view (cards, chart labels, stale warning, empty forecast), the planner (loading,
errors, saving a site) and login (redirect safety, expired and rejected tokens, wrong
password). API responses in tests are hand-written inputs, not real weather.

The map itself needs WebGL, which the test environment lacks, so it was checked by running
the site against a local API in a headless browser (with synthetic forecast values, since the
build machine cannot reach the weather APIs).
