# Road distances (OSRM)

SynapLogix can compute a run with two kinds of distance. The default is the
straight-line (Haversine) distance × 1.25, which needs no external service
and covers the 47 mainland destinations. OSRM gives kilometres along real car
routes, but a graph for all of mainland Spain needs about 25 GiB of disk and
12 GiB of Docker RAM to prepare, and the small Catalonia graph accepts only
25 points. Each run records which provider produced its kilometres
(`distance_source`), so results can always be told apart. The reasons are
recorded as decision DEC-13 in [decisions.md](decisions.md).

Back to the main [README](../README.md).

## Experimental road distances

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

### Selecting distances for an API run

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

### Local demo with Docker Compose

Configure `.env` and restore the database once as described in the main
[README](../README.md#database-and-api). With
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
