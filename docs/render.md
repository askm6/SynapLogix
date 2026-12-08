# Public demo on Render

Back to the main [README](../README.md).

## Single Docker web service on Render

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

Build and run the variant locally before publishing:

```powershell
docker build -f backend/Dockerfile --build-arg SYNAPLOGIX_IMAGE=render -t synaplogix-render .
docker run --rm -p 127.0.0.1:10000:10000 synaplogix-render
```

Open `http://127.0.0.1:10000/datos` and `/api/docs`. The process starts
with missing dependencies. Real database operations return HTTP 503 when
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

### Limit on pending optimizations

The demo has no sign-in, and its optimizations share one in-memory worker.
`start_render.sh` therefore sets `MAX_ACTIVE_RUNS=2` unless the service
defines its own value: while two runs are queued or running, `POST /optimize`
answers `429` with a `Retry-After` header and the interface shows the message.
Local runs and Docker Compose have no limit unless `MAX_ACTIVE_RUNS` is set.

### Restore and migrate an authorised SQL Server copy for Render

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
