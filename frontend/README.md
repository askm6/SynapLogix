# SynapLogix frontend

Web interface of SynapLogix, built with React, TypeScript and Vite. It covers the seven screens of section 5.5 of the project report (Home, Data, Fleet, Optimization, Results, Map and Compare), shows the routes on a Leaflet map over an OpenFreeMap vector base map and animates them with a truck simulator.

**Delivery area: all of mainland Spain.** Andorra and Portugal are not served: the destination catalogue has the 47 destinations in mainland Spain, the scenario generator only uses them, and imported orders for any other destination are rejected as unknown.

The interface is available in **Spanish (default)** and **English**, in **dark mode (default)** and light mode, with the SynapLogix identity: an Apple-style layout on frosted glass, built only from the four corporate colours (see [Visual style](#visual-style)).

The app works with the FastAPI backend or **without it** (demo mode). In demo mode a mock service layer returns the same entities and endpoints as the API, and an in-browser port of the calculation core solves the routes. Switching between them only means changing one environment variable.

## Getting started

You need Node.js 20 or later.

```bash
cd frontend
cp .env.example .env      # VITE_USE_MOCKS=true by default
npm install
npm run dev               # http://localhost:5173
```

| Command | What it does |
|---------|--------------|
| `npm run dev` | Development server with hot reload |
| `npm run build` | Type check and production build in `dist/` |
| `npm run preview` | Serves the production build |
| `npm test` | Unit tests (Vitest) |
| `npm run test:e2e` | Acceptance tests (Playwright). Run `npx playwright install chromium` once first |
| `npm run lint` | ESLint |
| `npm run format` | Prettier |
| `npm run fixtures` | Rebuilds the mock fixtures from the Python core (needs Python 3.11+) |

### Environment variables

| Variable | Default | Meaning |
|----------|---------|---------|
| `VITE_USE_MOCKS` | `true` | `true`: everything runs in the browser. `false`: every call goes to the API |
| `VITE_API_URL` | `http://localhost:8000` | Base URL of the FastAPI backend |

## Screens

| Path | Screen | Use cases | What it does |
|------|--------|-----------|--------------|
| `/` | Home | — | Latest run with its KPIs, scenarios, current fleet and quick access to Optimize |
| `/datos` | Data | CU-01, CU-02 | Scenarios and their orders; CSV/Excel import with row-by-row validation errors; synthetic scenario generator with seed (S1-S3 templates); product and destination catalogue |
| `/flota` | Fleet | CU-04 | Capacity, average speed, diesel consumption (L/100 km, with the cost per km it gives at today's diesel price) and optional driving-hours limit (ERR-08 validation); saved configurations |
| `/optimizacion` | Optimization | CU-05 | Scenario, algorithm (Clarke-Wright, OR-Tools, Metaheuristic), time limit and progress bar |
| `/resultados/:runId` | Results | CU-06, CU-08 | KPIs, validator outcome, routes and stops table, infeasible orders with their reason, CSV export, and a link to the map |
| `/mapa/:runId` | Map | CU-06 | Full-height map with one colour per route and the truck simulator |
| `/comparar` | Compare | CU-07 | 2 to 4 saved runs side by side, best value per indicator, difference from the reference and charts |

### Map and simulator

The map and the simulator have their own screen (`/mapa`), opened from Results or from the navigation bar. Results stays light (indicators and tables only), and the map only loads when it is opened. A finished run never changes, so it is loaded once and kept in the cache: moving between Results, Map and Compare does not call the API again.

The simulator plays the trucks of a run in simulated time: play, pause, restart, speed (1 to 24 simulated hours per second) and a time slider. Each truck leaves Mataró at its departure time, reaches each stop at its estimated arrival and returns to Mataró. Between two points its position is interpolated linearly in time. The trucks move at the full frame rate on their own map pane, outside React. Each truck is a dark disc ringed in its route's colour with the Fleet screen's truck icon, an arrow pointing where it is heading and its truck number; the central depot in Mataró shows the SynapLogix app icon; the clock, the slider and the side panel refresh five times per second. The side panel shows, for each truck, its status, delivered stops, next stop, estimated arrival and expiry margin, in orange below 6 hours. Clicking a route, a truck or a table row selects it on the map.

**Map and distance provider.** For a run computed with local OSRM, the API requests geometry in stop order from the same configured OSRM service. Failed routes are drawn as dashed schematic legs with a retry option. The browser skips public routing requests for these runs. The saved kilometres still come from the run matrix. For other runs, the map can show an illustrative road path (`src/lib/roads.ts`, `src/features/map/useRoadTimelines.ts`):

- When the API returns a road `geometry` for a route (OSRM on the server), the map uses it.
- Otherwise the browser asks the public OSRM servers (car profile on OpenStreetMap data: FOSSGIS at `routing.openstreetmap.de` first, the OSRM project's server if that one does not answer; free, no API key). The routes of a run are chained into as few requests as possible (up to 50 places each, since every route ends at the depot where the next one starts), sent one at a time, with pauses when a server answers 429. Each leg (depot → stop, stop → stop, stop → depot) comes from OSRM's own step geometry, so nothing is guessed.
- The paths are kept in memory and in `localStorage` (`synaplogix.roads.v1:*`, simplified to 2 m), so each sequence of places is fetched once per browser.
- A route appears on the map once its road path is known; a notice counts the routes still being drawn. If the servers cannot be reached, the notice says how many routes failed, those are drawn dashed between stops, and **Retry** asks again.
- The kilometres, times and costs of the solution are still the solver's (Haversine × 1.25 in mock mode): the road path is used to draw the route and to place the truck, at the same fraction of the leg as the solver's time.
- The public servers are meant for light use and can throttle requests. The displayed geometry never changes the run's distance provider, kilometres or costs.

## Visual style

The interface follows the look of Apple's websites (large, tight headlines, neutral grounds, pill-shaped controls, a frosted navigation bar floating at the top) with SynapLogix's own branding. Glassmorphism is the base of every surface.

**Corporate colours** (`src/styles/index.css`, `--sl-*`). The official logo files use exactly the first three; the fourth is the logo blue darkened so it can be read as text:

| Token | Colour | Use |
|-------|--------|-----|
| `--sl-black` | `#000000` | Ground of the dark theme |
| `--sl-white` | `#FFFFFF` | Light glass, text on dark |
| `--sl-blue` | `#3AA7FF` | Accent: active states, progress, ambient light, primary button in dark mode (black text) |
| `--sl-blue-deep` | `#0A6FC2` | Blue as text on light grounds and primary button in light mode (white text), 5.1:1 on white |

Status colours (`--ok`, `--warn`, `--danger`) are used only for states, always with a word. Route colours on the map and in the tables are a separate data palette, generated so that up to hundreds of routes stay distinguishable; the first one is the logo blue.

**Logo.** `src/components/Logo.tsx` shows the official full logo (mark, "SynapLogix" and the tagline "Intelligent routes. Smarter Logistics.") once, small, in the navigation bar: 33 px tall on phones, 44 px from 640 px up and 40 px in the single-row bar from 1536 px. `public/brand/synaplogix-logo-light.png` (black ink, light theme) and `synaplogix-logo-dark.png` (white ink, dark theme) are exported from the official `SynapLogixLogoAndTagline*.png`: framed on the exact outline of the artwork, given a transparent background and scaled to 3x the size shown, with the artwork and its colours unchanged.

**Favicon and app icons.** The official mark on Synap Black, so it reads on light and dark browser tabs: `public/favicon.ico` (16, 32 and 48 px), `public/brand/favicon-16.png` and `favicon-32.png` (one file per size so the browser never shrinks a large image; at these two sizes the strokes are slightly thickened before scaling so the brain does not turn grey), `synaplogix-app-icon.png` (180 px, iOS home screen) and, in `public/site.webmanifest`, 192 and 512 px icons plus a maskable 512 px icon with the mark inside the 80 % safe circle for Android. The files in `public/brand` are exported from the official `SynapLogixLogo*.png`: only cropped, scaled and given a transparent background, with the artwork and its colours unchanged.

**Glass levels**, as Tailwind utilities:

- `glass`: cards, KPI tiles, notices. Translucent fill, 28px blur at 180% saturation, a bright rim and an inner highlight.
- `glass-strong`: what floats over content: the navigation bar, sticky table headers, map tooltips.
- `glass-subtle`: controls inside a pane: inputs, segmented controls, secondary buttons, tables.

Two blue orbs of light (`body::before`) sit fixed behind the app so the glass always has colour to blur. The map screen's panels keep a translucent fill without blur, so the GPU does not re-blur the animated map on every frame.

**Type.** San Francisco on Apple devices and Inter (Google Fonts) elsewhere. Screen titles are 40-48px semibold with tight tracking; KPI figures 28px.

## Architecture

```
pages ──► features ──► hooks (TanStack Query) ──► services ──┬─► api/    (fetch → FastAPI)
  │           │                                              └─► mocks/  (fixtures + Web Worker solver)
  └───────────┴──► components/ui, lib, i18n, app/store (Zustand)
```

- **Pages** compose the features of each screen. They never call `fetch` or know whether mocks are on.
- **Hooks** (`src/hooks/queries.ts`) wrap every service call in TanStack Query: caching, loading and error states, and polling of a running optimization.
- **Services** (`src/services`) implement one interface, `Api` in `services/types.ts`, twice: `api/` over HTTP and `mocks/` in the browser. `services/index.ts` picks one with `VITE_USE_MOCKS`.
- **Types** (`src/types/entities.ts`) are the entities of section 4.4 in `snake_case`, defined as Zod schemas so the same definition validates data and types the code. `src/types/api.ts` adds the request and response shapes.

### Folder structure

```
frontend/
├─ e2e/                      Playwright tests: acceptance (PA-01, PA-05), every screen and the layout
├─ public/brand/             official logo (light and dark), favicons and app icons
├─ scripts/
│  └─ build_mock_fixtures.py builds the mock fixtures with backend/synaplogix
└─ src/
   ├─ app/                   router, layout (glass navigation bar), UI store
   ├─ pages/                 one file per screen
   ├─ features/
   │  ├─ data-import/        file reading, row validation, import panel
   │  ├─ scenario-generator/ generator form
   │  ├─ map/                route map and simulator
   │  └─ results/            KPI grid and routes table
   ├─ components/            UI kit (glass cards, buttons, inputs…), virtualized DataTable, logo
   ├─ hooks/                 TanStack Query hooks
   ├─ i18n/                  es.ts (source of keys), en.ts, translate and number/date formatters
   ├─ lib/                   simulator model, road paths, Mataró clock, CSV export
   ├─ services/
   │  ├─ api/                HTTP client and one call per endpoint
   │  ├─ mocks/              mock API, scenario generator, fixtures and solver (Web Worker)
   │  ├─ types.ts            the service contract
   │  └─ index.ts            chooses mocks or HTTP
   ├─ styles/                Tailwind and theme tokens
   └─ types/                 entities and API shapes
```

## API contract

The HTTP client calls these endpoints. Bodies and responses use the entities of section 4.4 in `snake_case`; the extra fields are listed in `src/types/api.ts`.

| Method and path | Body | Response |
|-----------------|------|----------|
| `GET /products` | — | `Product[]` |
| `POST /products/import` | `Product[]` | `ImportResult`. Upsert by `product_id`: new products are added, existing ones updated, none deleted |
| `GET /destinations` | — | `Destination[]` (includes the depot, `D000`) |
| `POST /destinations/import` | `Destination[]` | `ImportResult`. Upsert by `destination_id`; the depot `D000` is never replaced |
| `GET /orders?scenario_id=` | — | `Order[]`, each with `n_lines` and `units` (its lines and units, added up by the server) |
| `GET /orders/lines?scenario_id=` | — | `OrderLine[]`, each with its `line_number` (a product may appear on several lines of an order) |
| `POST /orders/import` | `{scenario: {name, type}, orders, order_lines}` | `ImportResult & {scenario}` |
| `GET /scenarios` | — | `ScenarioSummary[]` (scenario plus `n_orders`, `n_lines`, `total_units`) |
| `POST /scenarios/generate` | `{name, n_orders, mean_lines, max_units, seed}` | `ScenarioSummary` |
| `DELETE /scenarios/{scenario_id}` | — | `204` |
| `GET /fleet` | — | `FleetConfig[]`, newest first |
| `GET /fleet/current` | — | `FleetConfig` |
| `POST /fleet` | `FleetConfig` without `fleet_id` | `FleetConfig` (becomes current) |
| `POST /optimize` | `{scenario_id, fleet_id, algorithm, time_limit_s}` | `{run_id, status}` at once |
| `GET /results` | — | `Run[]` (finished runs), newest first |
| `GET /results/{run_id}` | — | `RunDetail` |
| `DELETE /results/{run_id}` | — | `204` |
| `GET /fuel-prices` | — | `FuelPrices`: the fuel prices of Mataró (average, lowest and highest of each fuel, diesel first) and whether they are `live`, `stale` (last saved reading) or `reference` |

**Mataró time and fuel.** Every date-time is Mataró local time (Europe/Madrid, CET/CEST); `lib/clock.ts` gives the live time of Mataró whatever the computer's time zone, and the header shows it next to the diesel price. `FleetConfig` carries `fuel_l_per_100km` (diesel per 100 km, every truck alike) instead of a cost per km: the cost comes from it and the diesel price in Mataró. A run plans from its `created_at` (no departure before it) and keeps the diesel price it started with: `RunKpis` adds `fuel_l_per_100km`, `fuel_litres`, `fuel_price_eur_l`, `fuel_price_status`, `revenue` (sales of the orders served), `lost_revenue` (sales of the infeasible orders) and `profit` (revenue - `total_cost`, the diesel); each `RouteDetail` adds `fuel_litres`, `fuel_cost` and `revenue`. They are `null` for runs made before fuel costs.

**Optimization progress.** `POST /optimize` returns immediately with a `run_id`. The interface then polls `GET /results/{run_id}` every second. While running, `RunDetail` carries `status` (`queued`, `running`, `done` or `failed`) and `progress` (0 to 1); when `status` is `done` it also carries `kpis`, `routes`, `stops`, `infeasible` and `validation_errors`.

`RunDetail.routes` extends the `routes` entity with `departure_at` and `return_at`, which the simulator needs, and an optional `geometry` (list of `[lat, lon]`) with the road path from OSRM. `algorithm` is `clarke_wright`, `ortools` or `metaheuristic`. Date-times are naive ISO strings (`2026-11-14T08:00:00`), as the Python core produces them.

**Errors.** The client reads FastAPI's `{"detail": "..."}` or `{"detail": {"message": "...", "field": "..."}}` and raises an `ApiError` with the HTTP status (section 5.6). A request with no answer in 30 seconds is aborted.

**Response checking.** Every response is validated against its schema in `src/services/api/schemas.ts` (built on the entity schemas of `src/types/entities.ts`). A response with a missing field or a wrong type fails at the call, naming the endpoint and the field, for example `GET /results → 0.total_km: expected number`. With the real API, a notice at the top of every screen says when the backend cannot be reached or answers outside the contract, with a **Retry** button.

**Validation.** The interface validates imported files before sending them (RF-04: missing columns, empty fields, invalid numbers, non-positive values, invalid dates, duplicates and unknown identifiers, each with its row and field). The API must validate again; its `ImportResult.errors` uses the same `RowError` shape. Order lines are identified by their order and line number, never by their product: the same product may appear on several lines of an order (REQ-01, AC-04). The lines file may carry an optional `line_number` column (a repeated number is the duplicate); without it the lines of each order are numbered in file order.

## Connecting the backend

1. Implement the endpoints of the table above in FastAPI, with the bodies and responses of `src/types/api.ts` (snake_case, naive ISO date-times). The data comes from the class database BDIADelivery on SQL Server ([database/README.md](../database/README.md)); its Spanish tables map to these entities as described in [docs/data/schema-mapping.md](../docs/data/schema-mapping.md).
2. Allow the frontend's origin in CORS (`http://localhost:5173` in development).
3. In `frontend/.env`, set `VITE_USE_MOCKS=false` and `VITE_API_URL` to the API address, and restart `npm run dev`.
4. Check the contract: `npm test` runs `src/services/contract.test.ts`, which checks that the mock service returns exactly the shapes of `schemas.ts` and that the client calls every endpoint with the right method, path, query and body. Against the real backend, `VITE_LIVE_API=1 VITE_API_URL=http://127.0.0.1:8000 npx vitest run src/services/api/live.test.ts` drives every endpoint and flow through this client, so every response is validated with `schemas.ts`; it leaves the database as it was. The mock service is the reference behaviour: catalogue imports add and update by id without deleting, `POST /optimize` returns at once and `GET /results/{run_id}` reports `progress` until `done`.
5. Optionally return `geometry` (the OSRM road path) in `RunDetail.routes`; without it the map fetches the road paths from the public OSRM servers.

## Mock mode

With `VITE_USE_MOCKS=true` the app works on its own:

- **Fixtures** come from the Python core: the 47 mainland provincial capitals and Mataró (`data/destinations.csv`), the product catalogue and scenario S1 (50 orders, seed 101), written by `scripts/build_mock_fixtures.py`. S1 was generated on 12 November 2026; as the application plans from now, its orders are moved to today and yesterday (the same days relative to each other), so its plan is the report's one.
- **Fuel prices** are a demo reading (diesel at 1.45 EUR/L and the other fuels), marked as reference data: demo mode has no connection to the Ministry's service.
- **Solver.** `services/mocks/solver/core.ts` is a port of `backend/synaplogix/routing.py` and `models.py`: date rules, infeasible orders, Clarke-Wright, simulated annealing, validator and KPIs. It runs in a Web Worker so the interface stays responsive. Clarke-Wright reproduces the Python core on S1 (24 trucks, 35,994.2 km, €39,593.58); a unit test checks it against `reference_s1.json`. Python and JavaScript can differ in the last digit of sin/cos, so both treat lengths closer than 1e-9 km as a tie and keep the first candidate; the test still compares routes regardless of direction as a safety net. The simulated annealing uses the same moves but its own random generator, so its results can differ slightly from Python.
- **OR-Tools** cannot run in the browser. In mock mode it runs the metaheuristic, and the results screen says so.
- **Generated scenarios** use the same rules as `data.py` with a different random generator: the same seed always gives the same scenario, but not the same orders as the Python generator.
- **Persistence.** Saved fleets, runs and scenario parameters are kept in `localStorage` (`synaplogix.mock.v3`; v3 replaced the fleets' cost per km by their diesel consumption, and data saved by v1 and v2 is discarded). Generated scenarios are rebuilt from their seed and the day they were generated instead of being stored. The **Reset demo** button in the top bar deletes all of it and starts again from the fixtures.

## Decisions

| Decision | Alternatives | Reason |
|----------|--------------|--------|
| Tailwind CSS v4 with CSS variables for the theme | CSS Modules, a component library | Glass effects and dark/light themes with little code; no visual style imposed by a library |
| TanStack Query for server data | Redux, plain `useEffect` | Caching, loading and error states and polling come built in |
| Zustand for interface state | React Context | Small, and persists theme, language and last selection |
| Own typed i18n (`es.ts`, `en.ts`) | i18next | Two languages and about 280 keys: a typed dictionary catches missing keys at compile time with no dependency |
| Zod schemas as the source of the types | Hand-written interfaces | One definition both validates data and types the code |
| Polling `GET /results/{run_id}` for progress | Server-sent events, WebSocket | Simplest to implement in FastAPI; one request per second is negligible |
| Mock solver ported from the Python core, in a Web Worker | Hand-written result fixtures | Any scenario or fleet can be optimized in the demo (scenario E2) and the numbers match the backend |
| React Router with lazy-loaded screens | One bundle | The map, the charts and SheetJS only download when their screen opens |
| SheetJS from its official CDN | `xlsx` from npm | The npm package is no longer updated and has known vulnerabilities |
| TanStack Table and TanStack Virtual | Plain tables | Sorting, filtering and tens of thousands of rows without slowing down (RNF-02) |
| Simulator: routes on a canvas, trucks as light HTML markers moved outside React, side panel refreshed 5 times per second | Re-render the map every frame | The routes are never redrawn while the trucks move; with scenario S3 (236 trucks, up to 103 on the road at once) the map keeps about 130 frames per second (7 ms per frame at the 90th percentile); the panel around the map has no backdrop blur so the GPU does not re-blur it on every frame |
| Wheel zoom only after clicking the map, off again when the pointer leaves it | Always on, always off | Scrolling the page never gets stuck on the map, and the wheel still zooms once you are working on it; buttons, double click, pinch and keyboard always work |
| Vector base map: OpenFreeMap (OpenStreetMap data) drawn by MapLibre GL inside Leaflet, Positron style on light and Dark on dark, names in the interface language | OpenStreetMap raster tiles; CARTO, Stadia or Mapbox | Sharp at every zoom (half steps, 4 to 18) and on high-DPI screens; no API key (requirement of the brief; CARTO now asks for one); a real dark style instead of inverting tiles. Without WebGL, or if the style cannot load, the map falls back to OpenStreetMap raster tiles |

## Tests

- **Unit (Vitest, `npm test`):** the mock solver against the Python core (PU-09 and S1 Clarke-Wright), import validation (PU-03, E5), the simulator model, the CSV export, the road paths (`lib/roads.test.ts`) and the API contract (`services/contract.test.ts`). `services/api/live.test.ts` runs the same client against the real backend when `VITE_LIVE_API` is set, and is skipped otherwise.
- **Acceptance (Playwright, `npm run test:e2e`):** E1, daily planning (PA-01), and E5, a file with an unknown product (PA-05); and `e2e/screens.spec.ts`, which goes through every screen and action (navigation, language and theme; Data: scenarios, orders, generator, catalogue and the three imports; Fleet; Optimization, Results, exports, Map and simulator, Compare, deleting a run and resetting the demo) and fails if the page logs an error; and `e2e/layout.spec.ts`, which opens every screen at 320, 375, 768, 1280 and 1536 px and fails if anything sticks out of the window or out of its box (card, pane, button or link). All run against the dev server in mock mode.

## Local Docker demo

The frontend image builds in API mode. Nginx serves the app and forwards
same-origin `/api` requests to `api:8000`. See the
[local demo command](../README.md#local-demo-with-docker-compose).

## Pending
- **Bundle size in mock mode.** The S1 fixtures (about 300 KB) are part of the main bundle. With the real backend they could be loaded only when `VITE_USE_MOCKS=true`.

## Creators

Creators: Adam Serroukh Kharchich, Marvin Esteban Gonzales & Maxime Pol Marcet
