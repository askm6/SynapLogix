# SynapLogix

**Intelligent routes. Smarter Logistics.**

Delivery planning and route optimization platform for perishable goods.

SynapLogix is being developed for IA DELIVERY SL, a manufacturer of short-shelf-life food products based in Mataró (Barcelona). The company currently outsources its deliveries and wants to bring them in-house with the smallest possible fleet of its own trucks. SynapLogix calculates the minimum number of trucks needed to serve every order across mainland Spain (Portugal and Andorra are out of scope), and guarantees that each order arrives before its most perishable product expires.

**Delivery area: all of mainland Spain.** Andorra and Portugal are not served.

> **Scope change.** The project brief includes deliveries to Portugal and Andorra. The team has decided not to deliver there, so the 18 destinations in Portugal and the one in Andorra (formerly D048-D066) were removed from `data/destinations.csv`. Every result below uses the 47 destinations in mainland Spain.

## The problem

From a technical point of view, this is a capacitated vehicle routing problem with time windows (CVRPTW):

- a single depot in Mataró, where every route starts and ends;
- a homogeneous fleet with the same capacity (in product units), average speed and diesel consumption for every truck, whose cost is the diesel it burns at the price in Mataró;
- orders that cannot be split between trucks;
- a delivery deadline for each order.

The objective is hierarchical. First minimize the number of trucks, then the total distance (and therefore the cost), and finally the total delivery time.

Each order's dates follow the rules of the project brief. Production starts the day after the order is received.

| Concept | Rule |
|---------|------|
| Expiry date of each line | order date + manufacturing days + shelf-life days |
| Expiry date of the order | the earliest expiry date among its lines |
| Ready date of the order | order date + 1 + the longest manufacturing time among its lines |

A truck leaves Mataró at 08:00 on the latest ready date among the orders it carries, and never before the moment the plan is made. Each order must arrive by 23:59 on its expiry date. All times are Mataró local times (Europe/Madrid, CET in winter and CEST in summer).

## Current status

| Part | Status |
|------|--------|
| Calculation core (Python) | Done and covered by unit tests |
| Web interface (React) | Done: works with the API, or on its own in demo mode |
| Database (SQL Server, class database `BDIADelivery`) | Running in Docker, restored from the class backup, with Alembic migrations; application tables for scenarios, fleets and optimization runs |
| REST API (FastAPI) | Every endpoint of the API contract: `GET /health`, the catalogue and its imports (`/products`, `/destinations`, `POST /products/import`, `POST /destinations/import`), scenarios and their orders (`/scenarios`, `POST /scenarios/generate`, `POST /orders/import`, `DELETE /scenarios/{id}`, `/orders`, `/orders/lines`), the fleet configurations (`/fleet`), the fuel prices of Mataró (`/fuel-prices`) and optimization with its results (`POST /optimize`, `/results`); every screen works against it. Runs in Docker next to SQL Server (`docker compose up`) or with uvicorn on the host |
| OR-Tools | Integrated in the API (`algorithm: ortools`) |
| OSRM | Optional local car-profile distances for API runs. The map requests local OSRM geometry for OSRM runs and uses public road paths for other runs |

### Calculation core

The calculation core lives in `backend/synaplogix`:

- **Data model and date rules.** Ready date and expiry date of every order.
- **Data loading and validation.** A reproducible synthetic scenario generator with a fixed seed.
- **Distances.** Estimated road distances between the 48 points (Mataró and 47 destinations in mainland Spain), computed as the Haversine distance × 1.25. This is the documented fallback for when the OSRM routing service is not available.
- **Clarke-Wright savings algorithm.** Used as the reference solution.
- **Simulated annealing.** An in-house metaheuristic that improves the reference solution with relocate, swap and 2-opt moves.
- **Validation and indicators.** An independent validator that checks capacity, expiry and single assignment of every order, a lower bound on the number of trucks, and KPIs: trucks, km, cost, hours, load factor and expiry margin.

### Web interface

The web interface is in `frontend/` (React, TypeScript and Vite; Leaflet with OpenFreeMap vector tiles drawn by MapLibre GL, with local OSRM geometry and illustrative public road paths for other runs). It has the Home, Data, Fleet, Optimization, Results, Map and Compare screens, in Spanish and English, with dark and light themes, and a truck simulator on the map. It can also run on its own (demo mode): a mock service layer with the same entities and endpoints as the API, and an in-browser port of the calculation core. Setting `VITE_USE_MOCKS=false` connects it to the API. See [frontend/README.md](frontend/README.md), which also documents the API contract the backend implements.

### Backend and database

The backend uses the class database **`BDIADelivery` on SQL Server 2022** (decision DEC-10, replacing the PostgreSQL database first planned in the P1 report), run with Docker Compose and restored from the class backup, so the whole team works with the same data (47 provinces, 500 customers, 1,500 destinations, 10,000 products, 133 orders and 17,689 order lines). The backup and the class MySQL dump are identical row by row, and `backend/scripts/verify_class_db.py` checks that a database is complete and correct. Its tables keep their Spanish names (`Clientes`, `Provincias`, `Destinos`, `Productos`, `Pedidos`, `LineasPedido`); the API translates them to the contract of the frontend, following [docs/data/schema-mapping.md](docs/data/schema-mapping.md). See [database/README.md](database/README.md).

The FastAPI application (`backend/app`) connects to it with SQLAlchemy and pyodbc and exposes `GET /health` (API and database status, rows per table), the catalogue reads, the fleet configurations and the optimization runs of the API contract, and the interactive documentation at `/docs` (the API's own address opens it). Every error answers in the contract's format, `{"detail": {"message", "field"}}`: invalid input `422`, unknown identifiers `404`, conflicts `409`, the database unreachable `503` and anything unexpected `500` (with the CORS headers, so the interface can show it). Schema changes go through Alembic migrations (`backend/migrations`); the application's own tables are added there without changing the class tables: `ConfiguracionesFlota` (`0002`), the optimization runs (`0003`), the scenarios (`0004`), the imports (`0005`), the scenario sequences (`0006`), the fuel costs (`0007`), the Mataró time defaults (`0008`) and the stored scenario totals (`0009`). The SQLAlchemy models match the database exactly (Alembic finds no differences) and the backend passes mypy with no errors.

How the catalogue reads map the class tables to the contract:

| Endpoint | From | Mapping |
|----------|------|---------|
| `GET /products` | `Productos`, `ProductosImportados` | Identifiers as text; price, manufacturing and shelf-life days as stored; imported products after the class ones, and an imported row with a class identifier replaces that product |
| `GET /destinations` | `Destinos`, `Provincias`, `DestinosImportados` | Name `"<Direccion>, <Ciudad> (<Provincia>)"`, latitude and longitude; the depot Mataró (`D000`), which the class database does not have, is added first |
| `GET /scenarios` | `Escenarios`, with the totals stored when each scenario was created (migration `0009`); those of `BDIA` counted from `Pedidos`/`LineasPedido` | The class orders form the fixed real scenario `BDIA` ("BDIADelivery"), listed last; generated scenarios come first, newest first |
| `GET /orders?scenario_id=` | `Pedidos` (BDIA) or `PedidosEscenario`, with each order's lines and units added up in SQL Server | Class orders keep their number (`"25"`), generated ones are `ORD0001`, ...; `order_date` is the date of `FechaPedido` (the class time stays in the database while DEC-04 is pending); `n_lines` and `units` let the Data screen show each order without downloading its lines |
| `GET /orders/lines?scenario_id=` | `LineasPedido` or `LineasPedidoEscenario` | Each line keeps its `line_number`, so a product repeated within an order stays on separate lines |

An unknown scenario answers `404` with `{"detail": {"message": ..., "field": "scenario_id"}}`.

The fleet endpoints read and write `ConfiguracionesFlota`: `GET /fleet` lists every configuration, newest first; `GET /fleet/current` returns the most recent one; `POST /fleet` saves a new one, which becomes current, and answers `201` with its `fleet_id` (`F` and three digits). They apply the same rules as the Fleet screen: capacity a positive whole number, speed above 0, diesel consumption (`fuel_l_per_100km`) above 0 and at most 100, driving-hours limit above 0 or `null`, and no other fields.

**Generated scenarios.** `POST /scenarios/generate` (`{name, n_orders, mean_lines, max_units, seed}`, the limits of the generator form) creates a training scenario `GEN0001`, `GEN0002`, ... (from a SQL Server sequence, so a deleted scenario's identifier is never given again: the interface caches orders by scenario) with the rules of the core generator (`synaplogix.data.generate_orders`, RF-05) over the catalogue (class plus imported rows): `mean_lines` ± 50 % lines of distinct products per order, 1 to `max_units` units per line, dated today in Mataró or the day before, for one of the class customers 1 to 120 and a random destination. The same parameters and seed always give the same orders. They are stored in `PedidosEscenario` and `LineasPedidoEscenario`, sent to SQL Server as JSON and unpacked with `OPENJSON` (500,000 lines take about 7 s; the largest scenario the form allows, 5,000 orders of about 500 lines, about 26 s, so the interface waits up to 2 minutes for this call). `GET /orders` and `/orders/lines` serialize their rows directly: 500,000 lines answer in about 2 s. `DELETE /scenarios/{id}` deletes a generated scenario with its orders and runs; `BDIA` and scenarios with a run in progress answer `409`. Under the literal expiry rule, orders with many lines are rarely deliverable in time with the class catalogue (its manufacturing times reach 15 days); with a few lines per order most are.

**Imports.** `POST /products/import` and `POST /destinations/import` take the rows of a file and add or update them by identifier, never deleting (RF-01, RF-02). They go to `ProductosImportados` and `DestinosImportados`, so the class tables stay exactly as distributed: the catalogue of the API is the class catalogue plus these rows, and an imported row with a class identifier replaces that row in the catalogue. The depot `D000` is never replaced. `POST /orders/import` (`{scenario: {name, type}, orders, order_lines}`, RF-03) creates a scenario `IMP0001`, `IMP0002`, ... with the file's orders, in file order. Lines are identified by their order and line number, never by their product, so the same product may appear on several lines of an order (REQ-01, AC-04): the lines file may carry a `line_number` column, and without it each order's lines are numbered in file order. The API checks every row again with the rules of the import screen (RF-04): missing columns, empty fields, invalid numbers, dates and coordinates, non-positive values, duplicates and unknown identifiers (destinations and products of the catalogue, orders of the file), plus orders without lines. Each error names the file row (the header is row 1) and the field (`order_lines.<field>` for the lines file), and an import with any error saves nothing. The import screen shows those errors like its own.

**Mataró time.** The whole application runs on the time of Mataró, the depot (`backend/app/core/clock.py`, `frontend/src/lib/clock.ts`): Europe/Madrid, with the changes to summer time (last Sunday of March) and back to winter time (last Sunday of October) from the IANA time zone database, never from the clock of the computer or of the SQL Server container (which runs in UTC). Every timestamp the application stores (scenarios, runs, fleets, imports) is Mataró local time; generated scenarios are dated today and yesterday in Mataró; a run plans from the moment it is requested, so no truck leaves before it (orders that would expire counted from then are reported as `would_expire`); and the header of the interface shows the live time of Mataró with CET or CEST.

**Fuel, costs and profit.** `GET /fuel-prices` gives the fuel prices of Mataró, where the trucks refuel, from the official service of the Ministry for the Ecological Transition (the data of the Geoportal de Gasolineras, free and without a key): every fuel sold at the town's stations, average, lowest and highest, with the time of the reading. The service is at `energia.serviciosmin.gob.es` (`FUEL_PRICES_URL`); it moved there from `sedeaplicaciones.minetur.gob.es`, which the backend still tries if the current address fails (`FUEL_PRICES_FALLBACK_URL`). The backend reads it at most every 15 minutes and saves the prices when they change (`PreciosCombustible`; the Ministry dates every answer with the time of the request, so an unchanged reading only updates when the last prices were read); when the service is down it serves the last saved prices (`stale`), and only before the first reading a reference diesel price (`reference`, 1.45 EUR/L, `FUEL_REFERENCE_DIESEL_EUR_L`). The interface shows them in its header (time and diesel) and on Home (every fuel). Every truck burns the fleet's `fuel_l_per_100km` of diesel (Gasóleo A): 32 L/100 km by default, the average of a refrigerated articulated truck in long-haul transport, cooling unit included. A run takes the diesel price of the moment it starts and keeps it, so its results do not change with the price: each truck's litres, fuel cost and sales; the run's diesel litres, cost (`total_cost`), sales of the orders served (quantity × sale price of each line), sales lost on the infeasible orders, and profit (sales minus diesel). Results, Compare and the CSV exports show them. The calculation core keeps a generic cost per km, which the application derives from the consumption and the diesel price.

**Optimization.** `POST /optimize` (`{scenario_id, fleet_id, algorithm, time_limit_s}`) stores a run in `Ejecuciones` and answers `202` with its `run_id` (`RUN` and four digits) and status `queued`. One worker thread runs them in order: it loads the scenario from SQL Server, marks infeasible orders (ERR-04, ERR-05), builds the Clarke-Wright reference and, for `metaheuristic` (seeded with the scenario's seed, or 1, as the interface's mock solver) and `ortools`, improves it until the time limit; then the independent validator checks it and routes, stops, infeasible orders and indicators are stored (`Rutas`, `Paradas`, `PedidosInviables`). The interface polls `GET /results/{run_id}` for `status` and `progress` (written at most twice a second). `GET /results` lists finished runs, newest first, and `DELETE /results/{run_id}` deletes one with its routes (`409` while it is still running). Runs left unfinished by a restart are marked `failed`, and a run that cannot be solved is `failed` with its reason (for example, an order to a destination without GPS coordinates, whose distances are not invented: AC-05). No database connection is held while a run solves. Haversine × 1.25 is the default (message `approximate_distances`). The optional `distance_provider` field selects the matrix for this run.

Measured on a laptop with the largest scenario the generator allows (5,000 orders over 1,446 class destinations, 3 lines each): Clarke-Wright takes 10 s from request to result, with a memory peak of about 0.8 GB; the metaheuristic and OR-Tools add their time limit. The distance matrix is computed once per pair and the Clarke-Wright savings with numpy, giving exactly the same distances and routes as before (checked on scenarios of 50 to 3,000 orders) about 7 times faster and with less than half the memory.

| Algorithm | Implementation |
|-----------|----------------|
| `clarke_wright` | The core's savings algorithm (reproduces S1: 24 trucks, 35,994.2 km) |
| `metaheuristic` | The core's simulated annealing from Clarke-Wright |
| `ortools` | OR-Tools routing (`backend/app/optim/ortools_vrp.py`): capacity, deadlines and the departure of each truck at the latest ready time of its orders (a departure dimension, so the model grows with orders plus trucks), a fixed cost per truck so fewer trucks come first, guided local search from Clarke-Wright for what remains of the time limit. Travel times are rounded down to the second, so Clarke-Wright's routes are always a valid start. It never returns a worse plan than Clarke-Wright. Its time model is a relaxation (rounding, and rest breaks that are not linear with a daily driving limit), so routes are re-checked with the core and split if late; with a driving limit the annealing usually finds fewer trucks. With no solution in time it keeps the reference (`fallback_reference`, ERR-07) |

**The class orders cannot be delivered in time.** The expiry rule of the assignment is applied literally (DEC-03, confirmed): every one of the 133 class orders expires before it is ready, so a run on `BDIA` gives 0 trucks and 133 infeasible orders (`would_expire`), the expected result. See DEC-03 in [docs/decisions.md](docs/decisions.md).

### Not implemented yet

The API can also use a local OSRM routing engine for selected runs. See the
local OSRM setup below.

## Repository structure

```
backend/
  synaplogix/
    models.py            entities and date rules
    data.py              data loading, input validation and scenario generator
    routing.py           distances, Clarke-Wright, simulated annealing, validator and KPIs
  tests/
    test_core.py         unit tests PU-01 to PU-09 and the metaheuristic test
  benchmark.py           scenarios S1-S3 and scalability test with the three algorithms (writes benchmark_results.json)
  benchmark_results.json results of the latest benchmark run
  measure_coverage.py    line coverage of the calculation core
  app/
    main.py              FastAPI application: CORS, GET /health and the routers
    api/catalog.py       GET /products, /destinations and their imports
    api/validation.py    row-by-row checks of imported rows
    api/scenarios.py     GET /scenarios, POST /scenarios/generate, POST /orders/import, DELETE /scenarios/{id}, GET /orders, /orders/lines
    api/fleet.py         GET /fleet, GET /fleet/current, POST /fleet
    api/optimize.py      POST /optimize, GET /results, GET and DELETE /results/{run_id}
    optim/runs.py        background runs: load the scenario, solve, store the result
    optim/ortools_vrp.py OR-Tools routing model
    api/schemas.py       response models of the API contract
    core/config.py       settings from .env (database connection, CORS)
    db/models.py         SQLAlchemy models of the six class tables and the application tables
    db/scenarios.py      orders of any scenario and the scenario generator
    db/session.py        engine and per-request session
  migrations/            Alembic: 0001_class_baseline is the schema of the class script, 0002 ConfiguracionesFlota, 0003 the run tables, 0004 the scenarios, 0005 the imports, 0006 the scenario sequences, 0007 fuel costs, 0008 Mataró time defaults, 0009 stored scenario totals
  scripts/
    restore_class_db.py  restores database/backups/BDIADelivery_SQLServer.bak, stamps the baseline and applies the migrations
    start_api.py         what the Docker image runs: applies the migrations, then starts uvicorn
    verify_class_db.py   checks rows, constraints, integrity and, optionally, every row against the MySQL dump
    verify_class_sources.py checks that the database comes exactly from the two class folders
  Dockerfile             image of the API (Python 3.14, ODBC Driver 18 for SQL Server)
database/
  README.md              tables of BDIADelivery, backups and schema changes
  backups/               class backup (.bak), never committed
  class/                 the class SQL Server script (schema reference)
data/
  destinations.csv       Mataró (D000) and the 47 mainland provincial capitals (D001-D047): all of mainland Spain
docs/
  requirements.md, decisions.md, data/schema-mapping.md
  diagrams/              figures 1 to 4 of the report (use cases, architecture, entity-relationship, scalability): sources, SVG and PNG
frontend/
  src/                   screens, map and simulator, service layer (HTTP and mock), types and texts
  e2e/                   Playwright tests: scenarios E1 and E5, every screen, and the layout from 320 to 1536 px
  scripts/               build_mock_fixtures.py: mock data generated with backend/synaplogix
```

The calculation core lives in `backend/synaplogix`, and the API uses it as it is: `backend/app/optim` adds the background runs and the OR-Tools model on top of it.

## Getting started

### Calculation core

You need Python 3.11 or later.

```bash
cd backend
python -m venv .venv                 # optional: a virtual environment (ignored by Git)
.venv/Scripts/activate               # Windows; on macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q                  # unit tests, with the application database disabled
python -m mypy app synaplogix tests migrations --ignore-missing-imports   # type check (no errors)
python measure_coverage.py           # line coverage of the calculation core
python benchmark.py                  # scenarios S1-S3 and scalability, with the three algorithms (about 8 minutes)
```

### Experimental road distances

From `backend/`, run:

```bash
python -m scripts.compare_road_distances
```

This offline comparison uses five synthetic orders, a fixed fleet, departure
time and seed, and a synthetic OSRM response fixture. Each algorithm receives
the same matrix for its provider. The output reports kilometres, trucks, time,
infeasible orders and the distance source. Search budgets are fixed, but
time-limited search can vary with hardware and load.

To try the same scenario with an authorised car-profile OSRM instance already
running on loopback, pass `--local-osrm-port 5000`. The command's only network
target is `127.0.0.1`. It requests one directed table with a limit of 12 points,
including the depot, and a 10-second HTTP timeout. It rejects missing links,
invalid distances and road-access displacements greater than 100 m.

OSRM supplies kilometres along its selected car routes. SynapLogix computes
hours with the same fleet speed and rest rules for both providers. This
experiment does not validate truck height, weight or access restrictions.
The application keeps Haversine × 1.25 as its default.

#### Selecting distances for an API run

Send `"distance_provider": "osrm"` in `POST /optimize` to request road
distances. Use `"distance_provider": "haversine"` for the geographic
approximation. Existing requests that omit the field continue to use
Haversine × 1.25. The solver and validator use one directed matrix in km.
`GET /results/{run_id}` returns the existing `distance_source` for
completed runs, including the OSRM car profile and matrix fingerprint.

The worker requests one table for the depot and the unique destinations
needed for the run. The bundled Catalonia graph allows 25 total points.
The mainland configuration allows 300 total points. The worker reports
an error if OSRM is unreachable, a point
is outside the configured bounds, a connection is missing, or a coordinate
is invalid or too far from the snapped road. It never switches providers
after a failure. The table lookup has its own timeout, separate from the
algorithm search budget. Fleet speed and rest rules still come from the
optimizer.

The Compose overlay connects the API to `osrm:5000`. Host-run development
defaults to loopback and can set `OSRM_HOST` and `OSRM_PORT` in the
backend environment. Set `OSRM_BOUNDS` to the graph's bounding rectangle
(west, south, east, north). This is a preliminary check. The worker also
validates connections and road-access displacement. `OSRM_SNAP_LIMIT_M`
defaults to 100 m. The car profile supplies road distances. Truck
access and restrictions have not been validated.

The local graph covers a small Catalonia extract. The 60-order, 25-point
integration case checks this API path. Nationwide scenarios need a matching
graph and a separately validated matrix-size and resource budget.

#### Local demo with Docker Compose

Configure `.env` and restore the database once as described below. With
Docker Desktop running, prepare the Catalonia graph from the repository root:

```powershell
.\scripts\prepare-osrm.ps1
docker compose --env-file .env --env-file .osrm-local/compose.env -f docker-compose.yml -f compose.osrm.yml up -d --build
```

Preparation downloads the Catalonia PBF from Geofabrik and clips it to
`1.90,41.30,3.00,42.15` (west, south, east, north). Keep 4 GiB of disk space
free. The clip and car-profile CH graph are prepared under a 2.25 GiB
container memory limit. The map, checksums, graph, version information and
Compose environment file stay under the ignored `.osrm-local/` directory.
Open `http://localhost:5173`. The browser calls the same origin at
`/api`. Nginx forwards those calls to `api:8000`. The API connects to
`db:1433` and `osrm:5000` on the Compose network. Stop the demo using the
same Compose options and `down`. The SQL Server volume and graph stay
available between starts. This setup is for local use.

For mainland Spain use `.\scripts\prepare-osrm.ps1 -Region Peninsula`
and replace `.osrm-local/compose.env` with
`.osrm-local/compose.peninsula.env` in the start command. The preparation
stores both graphs separately and clips the Spain extract with an offshore
polygon that excludes the Canary and Balearic archipelagos and North African
territories.

**Preparing a graph.** The script reports the map and its bounds,
workspace free disk and Docker total and available RAM before downloading
the map. The recommended mainland preparation budget is 25 GiB of free disk
and 12 GiB of total Docker RAM, with at least 10 GiB available for the
processing container. These estimates govern this workflow. A failed
preflight means the machine misses that budget. It does not establish a
hardware minimum for OSRM. Processing is limited to 10 GiB of memory with
no swap, four CPUs and 120 minutes across the three stages. The script also
stops processing if free workspace disk falls below 2 GiB. Downloading has
a separate size and time limit. A failed run leaves the existing selection
in place. Use `-RefreshMap` to fetch a new snapshot.

**Reusing a graph.** On an authorised machine, run the preparation command
above. Copy its output directory, including `manifest.json` and every
`experiment.osrm*` graph file, to a new direct subdirectory of
`.osrm-local/graphs/`. Supply the package through a source you trust.
SHA-256 checks whether the files match the manifest. It does not establish
who prepared the package. Install the same official OSRM image referenced
by the manifest under the expected tag, then run:

```powershell
.\scripts\prepare-osrm.ps1 -Region Peninsula -GraphPath .osrm-local/graphs/peninsula-transfer
```

Adoption checks the manifest, the image digest and platform, the region,
algorithm, profile and graph file hashes. It skips the PBF download and the
preparation budget. The separate service check defaults to 4 GiB for the
peninsula and 1.5 GiB for Catalonia. Use `-ServiceMemoryMiB` to set the
budget for that check and the resulting Compose configuration. The
peninsular service uses memory-mapped graph files. The service budget is a
limit for this check, not a measured minimum or a capacity claim.

For either path, a temporary OSRM instance opens the graph read-only and
checks `/table` and `/route` on two known points. Only a successful check
writes the region's Compose environment file. Running services are not
restarted. Use `up -d` with that file to start serving the selected graph.
This confirms basic service operation. Mainland coverage and the 262-point
`GEN0003` matrix require separate validation. Existing graphs without the
new file inventory can still run through their current Compose
configuration. The transfer path requires a manifest with the inventory.

The local HTTP service provides both `/table` and `/route`. The table
uses distances in metres before conversion to kilometres in the comparison.
The clip can affect routes near its border. The optimisation form chooses
the provider and the result and CSV report its provenance. For local OSRM runs the API requests `/route` geometry from the same
configured OSRM service. If a route cannot be drawn, the map shows dashed
schematic legs and offers a retry. The geometry is recreated in stop order.
The saved kilometres still come from the original distance matrix.
For Haversine runs the displayed road line, when available, is illustrative.

With `--public-road-access`, both providers use the same coordinate
overrides in `backend/tests/fixtures/osrm/public_road_access.json`.
The original fixture and the orders, fleet, dates, seed and search budget
remain as defined by the comparison. The variant records nearby roads
reviewed in the local OpenStreetMap extract, with the OSM way ID and the
reason for each change. These are mapped positions on road segments.
Delivery entrances and suitability for trucks remain unverified. The
output includes stop order, arrival and expiry margin for each route.
Omit the flag to use the original coordinates and its road-access check.

### Database and API

You need Docker Desktop and the class backup `BDIADelivery_SQLServer.bak`. Everything can run in Docker:

```bash
cp .env.example .env                 # then set MSSQL_SA_PASSWORD to a strong password
cp <path>/BDIADelivery_SQLServer.bak database/backups/
docker compose up -d --build         # SQL Server 2022 on port 1433, the API on port 8000 and the frontend on port 5173
python backend/scripts/restore_class_db.py   # first time only: restores BDIADelivery and applies the migrations
python backend/scripts/verify_class_db.py    # optional: checks that it is the complete and correct class database
```

The API answers at `http://localhost:8000` (its address opens `/docs`; `/health` reports the database). The image (`backend/Dockerfile`: Python 3.14 and Microsoft's ODBC Driver 18 for SQL Server) applies the migrations each time it starts, and runs one uvicorn process, because the optimization runs are queued in it. Until the class database is restored, it starts anyway and every endpoint answers `503`; once restored, no restart is needed. If the restore script cannot apply the migrations on your machine (they need the ODBC driver on the host), `docker compose restart api` applies them. `docker compose logs -f api` shows the API's log.

#### Run the backend suite against disposable SQL Server

With Docker Desktop running and the SQL Server 2022 image available, run
from the repository root.

```powershell
python scripts/test-backend-isolated.py
# For a backup outside this checkout, supply --backup <path-to-class-backup>.
```

The runner mounts the original class backup read-only, restores it as
`SynapLogixTests` in a disposable SQL Server and applies Alembic before
pytest. It creates a private Docker network without published ports, passes
its own database settings and removes its containers and network when done.
Regular pytest runs disable the application database before the test client
starts. The optional live OSRM test still needs a separate local graph.

The three class catalogue/scenario tests, the two catalogue import count
tests and the unknown-`GEN0001` check assume the original catalogue and no
extra scenarios. In the previous validation, 183 passed and those six
failed on a copy of the demo database. A separate targeted rerun of the
six passed with the clean baseline.

### Single Docker web service on Render

The Render image serves the real API client through Nginx. Use the
repository root as the build context, `backend/Dockerfile` as the Dockerfile
and `SYNAPLOGIX_IMAGE=render` as a non-secret environment variable.
Render passes that setting as a Docker build argument. Keep the image's
default Docker command. Nginx listens on Render's `PORT` (10000 by default)
and proxies to a single Uvicorn process on the container loopback port 8000.

| URL path | Purpose |
|---|---|
| `/datos`, `/mapa` and other application routes | React SPA, including direct visits and reloads |
| `/api/docs` and `/api/openapi.json` | Swagger UI and OpenAPI with the public `/api` prefix |
| `/api/live` | Render HTTP health check for the proxy and API process |
| `/api/health` | SQL Server connection status for operators |
| `/api/map/osrm-route` | Map geometry from the configured OSRM service |

The Render proxy requires HTTP Basic authentication on every route except
the exact `/api/live` health endpoint. Before deploying, create the
`synaplogix-demo.htpasswd` secret file in Render's Environment settings.
Use a single bcrypt entry for the `demo` user (`htpasswd -nB demo` prompts
for the password). Render mounts the file at
`/etc/secrets/synaplogix-demo.htpasswd`. Keep the production credential in
Render's secrets and share the password through the team's private channel.
The image exits at startup if the secret file is missing or malformed.

Build and run the variant locally with a throwaway bcrypt test credential.

```powershell
docker build -f backend/Dockerfile --build-arg SYNAPLOGIX_IMAGE=render -t synaplogix-render .
docker run --rm -p 127.0.0.1:10000:10000 --mount "type=bind,source=$testCredentialFile,target=/etc/secrets/synaplogix-demo.htpasswd,readonly" synaplogix-render
```

`$testCredentialFile` is the absolute path to the disposable test file.
Open `http://127.0.0.1:10000/datos` and `/api/docs`, and sign in as `demo`.
The process can start with SQL Server and OSRM unavailable.
Real database operations return HTTP 503 when
SQL Server is unconfigured. Requests for OSRM geometry or optimisation
return HTTP 503 when OSRM is unconfigured. The Render image and the browser
use the real API throughout.

- Set `DATABASE_URL` (SQLAlchemy/pyodbc) or the existing SQL Server variables
  `DB_HOST`, `MSSQL_PORT`, `DB_NAME`, `DB_USER` and `MSSQL_SA_PASSWORD`
  at runtime. Use a SQL Server address reachable from the Render service
  and the connection settings required by that server. Provision and migrate
  the database separately. The Render process does not restore or migrate it.
- Set `OSRM_HOST` and `OSRM_PORT` to the reachable OSRM service. Configure
  `OSRM_BOUNDS` and `OSRM_MAX_LOCATIONS` to match its prepared graph and
  table limit. Rendering the map and calculating distances use that same
  destination service.

Keep secrets in the runtime settings. The Docker build only needs the
non-secret image selector. Render's Free plan can be used for a smoke
check and sleeps when idle. A connected deployment depends on working
SQL Server and OSRM endpoints and on sufficient resources for its workload.
Keep one replica while the job queue is in memory, and deploy when no
optimisations are queued or running. The root Compose workflow remains
available for local development.

#### Restore and migrate an authorised SQL Server copy for Render

Use a dedicated database such as `SynapLogixRender` and two separate
identities. The operator restores and migrates the copy. The application
login can read and write the application tables in that copy, with no
server administration or schema migration permissions. Approve the data
for use with this public application before connecting it, including
what its API lets visitors read and write.

1. Confirm with the server owner that the SQL Server version can restore
   the backup, that a separate database is permitted, and that Render has
   an authorised private route to the SQL hostname and TCP port.
   Render's private network does not join the school's VPN. If the
   database is VPN-only and Render has no authorised route into it,
   stop here. Your computer's VPN connection does not provide that route.
   See [Render private networking](https://render.com/docs/private-network).
2. The authorised SQL Server operator places the approved backup in
   storage readable by SQL Server and checks it with
   `RESTORE HEADERONLY`, `RESTORE VERIFYONLY` and `RESTORE FILELISTONLY`.
   Check that the destination database name is unused. Restore the
   selected full backup with `RESTORE DATABASE [SynapLogixRender]`,
   `WITH MOVE` for every data and log file to unused paths, and
   `RECOVERY`. Use the selected backup set number if applicable.
   Omit `REPLACE`. The repository's restore script targets local Compose.
3. From an authorised environment with the backend dependencies and
   ODBC Driver 18, inject the operator's `DATABASE_URL` using a secret
   store. Verify `SELECT DB_NAME()` returns the new copy. From `backend/`
   run `python -m alembic current`. If this is the original unversioned
   class backup and its schema matches the baseline, run
   `python -m alembic stamp 0001_class_baseline`. For an already versioned
   copy, keep its recorded revision. If the origin or schema is unclear,
   stop before stamping. Then run `python -m alembic upgrade head` and
   compare `python -m alembic current` with `python -m alembic heads`
   from the revision being deployed.
4. After approval, set `DATABASE_URL` in Render's backend environment
   with the application's restricted login. Use
   `mssql+pyodbc:///?odbc_connect=<URL-encoded ODBC connection string>`.
   Assemble the ODBC string with the fields below and encode the entire
   string once. Use ODBC escaping for credentials with special characters.
   Use a hostname matching the SQL Server certificate and a CA trusted
   by the container. Store the complete URL as a secret.

   ```text
   DRIVER={ODBC Driver 18 for SQL Server};
   SERVER=<private-sql-host>,<tcp-port>;
   DATABASE=SynapLogixRender;
   UID=<application-login>;
   PWD=<application-password>;
   Encrypt=yes;
   TrustServerCertificate=no;
   ```

   Alternatively, the code accepts `DB_HOST`, `MSSQL_PORT`, `DB_NAME`,
   `DB_USER`, `MSSQL_SA_PASSWORD` (the password for `DB_USER`) and optional
   `DB_ODBC_DRIVER`. This form trusts the server certificate for local
   development. Prefer `DATABASE_URL` for Render with certificate
   validation enabled. It takes precedence over those fields.
5. After configuration is authorised and applied, check `/api/health`
   for `database.status=ok`, then load catalog data, fleet, scenarios
   and saved results in the frontend. Validate writes and optimisation
   only with an approved test case on the copy. OSRM is a separate
   dependency for road routing.

To work on the API itself, run it on the host instead, with auto-reload; this needs the **ODBC Driver 18 (or 17) for SQL Server** on your machine:

```bash
docker compose up -d db              # only SQL Server
cd backend
uvicorn app.main:app --reload        # http://localhost:8000/health and /docs
```

If port 8000 is taken on your machine, set `API_PORT=8001` in `.env` for the container, or start uvicorn with `--port 8001`, and set `VITE_API_URL=http://localhost:8001` in `frontend/.env`. For read-only frontend contract checks, run `VITE_LIVE_API=1 VITE_API_URL=http://127.0.0.1:8000 npx vitest run src/services/api/live.test.ts` from `frontend/` in a POSIX shell, or set those variables with `$env:` in PowerShell. Write cases require `VITE_LIVE_API_WRITE=1` and an explicitly prepared loopback API serving the disposable `SynapLogixTests` database. On Windows, `127.0.0.1` avoids a short delay that `localhost` adds to every new connection from scripts, because uvicorn listens on IPv4 only.

### Web interface

You need Node.js 20 or later.

```bash
cd frontend
npm install
npm run dev                          # http://localhost:5173
npm test                             # unit tests
```

If you change `data/destinations.csv`, run `npm run fixtures` in `frontend/` to rebuild the mock data.

## Input data

All files use a semicolon as the field separator and a dot as the decimal separator.

| File | Header |
|------|--------|
| `products.csv` | `product_id;name;sale_price;manufacturing_days;shelf_life_days` |
| `destinations.csv` | `destination_id;name;latitude;longitude` |
| `orders.csv` | `order_id;order_date;customer_id;destination_id` |
| `order_lines.csv` | `order_id;product_id;quantity` |

## Results

These results come from `backend/benchmark.py` (`benchmark_results.json`), which runs the three algorithms of the API at a fixed cost per km, as the P1 report did: a test fleet of 60,000 units per truck, 70 km/h and €1.10 per km, with no driving-time limit, estimated distances and the 47 mainland provincial capitals. The simulated annealing and OR-Tools start from Clarke-Wright and run for 10, 30 and 60 seconds in S1, S2 and S3.

| Scenario | Orders | Clarke-Wright | Simulated annealing | OR-Tools | Lower bound | Infeasible orders |
|----------|-------:|--------------:|--------------------:|---------:|------------:|------------------:|
| S1       |     50 | 24 trucks · 35,994 km | 21 trucks · 33,178 km | 21 trucks · 33,400 km |          19 |  2 |
| S2       |    200 | 95 trucks · 127,147 km | 85 trucks · 117,241 km | 84 trucks · 118,459 km |          76 | 16 |
| S3       |    500 | 236 trucks · 324,785 km | 214 trucks · 296,742 km | 217 trucks · 307,834 km |         199 | 26 |

No solution violates the capacity or expiry constraints. Infeasible orders cannot reach their destination before expiring, even on a direct route, so they are reported with their reason and excluded from the plan. Both optimizers use 8 to 13 % fewer trucks than Clarke-Wright, and neither always wins: OR-Tools needs one truck fewer in S2, the simulated annealing three fewer in S3.

Sections 7.3 to 7.5 of the project report show these same figures; figure 4 (scalability) is drawn from the same file.

## Creators

Creators: Adam Serroukh Kharchich, Marvin Esteban Gonzales & Maxime Pol Marcet 
