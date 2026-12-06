# Database

SynapLogix uses the class database **BDIADelivery** on **SQL Server 2022**, run locally with Docker Compose. It replaces the PostgreSQL database planned in the P1 report (decision DEC-10 in [docs/decisions.md](../docs/decisions.md)).

![Entity-relationship model of BDIADelivery](../docs/diagrams/fig3-entity-relationship.png)

## Tables

| Table | Rows | Key | Content |
|-------|-----:|-----|---------|
| `Provincias` | 47 | `IdProvincia` | The 47 provinces of mainland Spain |
| `Clientes` | 500 | `IdCliente` | Customers: name, tax ID (`CIF`, unique), phone, email |
| `Destinos` | 1,500 | `IdDestino` | Delivery addresses: street, city, province, country, postcode, `Latitud`/`Longitud` and a `geography` point (SRID 4326); 31 or 32 per province |
| `Productos` | 10,000 | `IdProducto` | Products: sale price, average manufacturing days (≥ 0) and shelf-life days (> 0) |
| `Pedidos` | 133 | `IdPedido` | Orders: date, customer and destination |
| `LineasPedido` | 17,689 | `IdPedido`, `NumeroLinea` | Order lines: product and quantity (1 to 500); 133 lines per order, 819,617 units in total |

### Application tables

Tables SynapLogix adds through its own migrations, next to the class tables and without changing them:

| Table | Rows | Key | Content |
|-------|-----:|-----|---------|
| `ConfiguracionesFlota` | 1 | `IdFlota` | Fleet configurations saved from the Fleet screen (`F001`, `F002`, ... in the API): capacity in product units, average speed (km/h), diesel consumption (`ConsumoLitros100Km`, L/100 km, every truck alike; it replaced the cost per km in migration `0007`) and an optional daily driving-hours limit, all checked > 0, and the creation date (Mataró time). The most recent one is the current fleet. Migration `0002` creates it with the test fleet of the report as `F001` (60,000 units, 70 km/h, no limit); migration `0007` gives it 32 L/100 km |
| `ProductosImportados` | 0 | `IdProducto` (text) | Products of `POST /products/import`: name, sale price (≥ 0), manufacturing days (≥ 0) and shelf-life days (> 0). With the identifier of a class product they replace it in the catalogue of the API |
| `DestinosImportados` | 0 | `IdDestino` (text, never `D000`) | Destinations of `POST /destinations/import`: name, latitude, longitude and optional km from Mataró |
| `Escenarios` | 1 | `IdEscenario` | Every scenario: `BDIA` (the class orders, real, origin `class`), generated ones (`GEN0001`, ..., training, origin `generated`, with seed, number of orders, mean lines and maximum units) and imported ones (`IMP0001`, ..., origin `imported`). The numbers come from a sequence per kind (migration `0006`), so an identifier is never reused after its scenario is deleted. A scenario never changes once created, so its totals (`NumPedidos`, `NumLineas`, `TotalUnidades`) are stored then (migration `0009`); `BDIA` counts the class tables |
| `PedidosEscenario` | 0 | `IdEscenario`, `IdPedido` | Orders of generated (`ORD0001`, ...) and imported scenarios: position (`Orden`), date, customer and destination (text identifiers of the class or imported catalogue, checked by the API) |
| `LineasPedidoEscenario` | 0 | `IdEscenario`, `IdPedido`, `NumeroLinea` | Their lines: product (text identifier) and quantity (> 0) |
| `Ejecuciones` | 0 | `IdEjecucion` | Optimization runs (`RUN0001`, ... in the API): scenario (FK), fleet (FK), algorithm, time limit, status (`queued`, `running`, `done`, `failed`), progress 0 to 1, message, and when done the indicators of section 7.1, the validator's result and the fuel and money (migration `0007`): consumption, diesel price in Mataró and its origin (`live`, `stale` or `reference`), litres, diesel cost (`CosteTotal`), sales of the orders served, lost sales and profit. The creation time (Mataró) is also the moment the run plans from |
| `Rutas` | 0 | `IdRuta` | One route per truck of a run (unique truck number per run): km, duration, units, load factor, departure and return, and the truck's diesel litres, fuel cost and sales |
| `Paradas` | 0 | `IdRuta`, `Orden` | The stops of a route in visiting order: order and destination (API identifiers), estimated arrival and expiry margin |
| `PedidosInviables` | 0 | `IdEjecucion`, `IdPedido` | Orders of a run no truck can serve: `does_not_fit` (ERR-04) or `would_expire` (ERR-05) |
| `PreciosCombustible` | 0 | `IdLectura` | The fuel prices of Mataró read from the Ministry's service, one row per change of prices (migration `0009`): the Ministry's time of the first reading with those prices, the last time they were read, stations, and the average, lowest and highest price of each fuel (JSON). The last one is served when the service is down |

Deleting a scenario deletes its orders and its runs, and deleting a run deletes its routes, stops and infeasible orders (`ON DELETE CASCADE`). Stops and infeasible orders keep the order identifier of the API as text (`"25"` for a class order, `ORD0001` for a generated one), without a foreign key, because a run's orders come from either place.

Class foreign keys: `Destinos.IdProvincia → Provincias`, `Pedidos.IdCliente → Clientes`, `Pedidos.IdDestino → Destinos`, `LineasPedido.IdPedido → Pedidos`, `LineasPedido.IdProducto → Productos`. The same product can appear on several lines of an order (1,130 order/product pairs do): lines are identified by `NumeroLinea`, never by the product.

The database keeps the collation of the class backup, `Modern_Spanish_CI_AS`. The mapping of these tables to the API contract of the frontend is in [docs/data/schema-mapping.md](../docs/data/schema-mapping.md).

## Sources and verification

The class supplied the database in three forms. All three agree:

| Source | What it is | Use in SynapLogix |
|--------|-----------|-------------------|
| `BDIADelivery_SQLServer.bak` | SQL Server backup with schema and data | **The team database**: restored as is |
| `BDIADelivery_MySQL.sql` | MySQL dump of the same database | Cross-check: every one of its rows is identical to the restored backup |
| `Scripts/SQLServer.txt`, `Scripts/MySQLWorkbench.txt` | Scripts that create the schema and fill it with random data | Schema reference ([class/BDIADelivery_SQLServer.sql](class/BDIADelivery_SQLServer.sql)); the MySQL script defines the same tables with MySQL types (`POINT SRID 4326`, `CURRENT_TIMESTAMP`) |

Running the scripts does **not** reproduce the class data: they generate new random values (`NEWID()`) on every run, and with different volumes (5,000 orders of 200 lines). The backup is the shared, fixed copy, so the whole team restores it.

`backend/scripts/verify_class_db.py` checks that a database is the complete and correct class database:

- rows per table (table above);
- schema of the class tables: 6 primary keys, 1 unique key, 5 foreign keys and 3 checks, all enabled and trusted (the application tables are not counted);
- no orphan rows; every `Coordenadas` point equals `Latitud`/`Longitud` with SRID 4326; every destination inside mainland Spain;
- `DBCC CHECKDB` with no errors;
- with `--mysql-dump`, every row compared with the MySQL dump, value by value.

Result on 2026-12-03: all checks pass, and the 29,869 rows are identical in the backup and in the dump.

`backend/scripts/verify_class_sources.py` checks that the database comes exactly from the two class folders (`Scripts/` and `BDIADelivery_MySQL/`):

```bash
python backend/scripts/verify_class_sources.py --scripts <path>/Scripts --dump-folder <path>/BDIADelivery_MySQL
```

- files: the backup in `database/backups/` is byte for byte the class backup (SHA-256), `database/class/` holds `SQLServer.txt` unchanged, and the dump defines its tables exactly as `MySQLWorkbench.txt`;
- the backup, restored again side by side, has exactly the rows (every column, geography points included), schema, collation and database options of the database the application uses;
- the DDL of `SQLServer.txt`, run in a scratch database, builds exactly the same six tables (45 columns, keys, foreign keys, checks and defaults);
- every row follows the rules of the scripts that do not depend on chance: provinces and their order, customer and destination patterns, each destination inside its province's area, product names and shelf lives, value ranges, products 1 to 1,000 on the lines and one order date;
- every row and every point is identical in the MySQL dump.

Result on 2026-12-04: all checks pass. The only difference from the scripts is the one described above: the backup has 133 orders of 133 lines, not the 5,000 orders of 200 lines the scripts would generate. It also keeps the backup's AUTO_CLOSE option, so `sys.databases` shows no collation while the database is closed.

## Getting started

1. Copy `.env.example` to `.env` at the repository root and set `MSSQL_SA_PASSWORD` (at least 8 characters with upper case, lower case, digits and symbols).
2. Put the class backup in `database/backups/` (it is not committed):

   ```
   database/backups/BDIADelivery_SQLServer.bak
   ```

3. Start SQL Server (and the API) and restore the backup:

   ```bash
   docker compose up -d --build                    # or: docker compose up -d db (only SQL Server)
   python backend/scripts/restore_class_db.py      # --replace overwrites an existing BDIADelivery
   python backend/scripts/verify_class_db.py       # optional: --mysql-dump <path>/BDIADelivery_MySQL.sql
   ```

The container mounts `database/backups/` read-only at `/var/opt/mssql/backup`; the data lives in the `mssql-data` volume, so it survives restarts (`docker compose down -v` deletes it). The backend connects with the **ODBC Driver 18 (or 17) for SQL Server**, which the API image includes. The restore script restores the backup with `sqlcmd` inside the SQL Server container; running it again on an existing database restores nothing and only applies pending migrations (`--replace` restores it again).

## Schema changes

Schema changes go through Alembic migrations in `backend/migrations/`. The first revision, `0001_class_baseline`, is the schema of the class script: on a database restored from the backup it is only stamped as applied; on an empty database `alembic upgrade head` creates the six tables. The restore script stamps `0001` after a restore and then runs `alembic upgrade head`, which applies the application migrations. The API container does the same each time it starts (`backend/scripts/start_api.py`): a database that has the class tables but no migration record is stamped `0001`, then upgraded, so a database restored with `sqlcmd` alone is completed there too:

| Revision | Change |
|----------|--------|
| `0001_class_baseline` | The six class tables, as in the class script |
| `0002_fleet_configurations` | `ConfiguracionesFlota`, with the test fleet `F001` |
| `0003_optimization_runs` | `Ejecuciones`, `Rutas`, `Paradas` and `PedidosInviables` |
| `0004_scenarios` | `Escenarios` (with `BDIA`), `PedidosEscenario`, `LineasPedidoEscenario`; runs reference their scenario; order identifiers of the results become text |
| `0005_imports` | `ProductosImportados`, `DestinosImportados`; scenario orders and lines rebuilt with text identifiers (generated orders become `ORD0001`, ..., keeping their rows); stop destinations become text |
| `0006_scenario_sequences` | `SeqEscenariosGenerados` and `SeqEscenariosImportados`: the numbers of `GEN…` and `IMP…` scenarios, never given twice |
| `0007_fuel_costs` | `ConsumoLitros100Km` replaces `CostePorKm` in `ConfiguracionesFlota` (32 L/100 km for existing fleets); fuel and money columns in `Ejecuciones` and `Rutas`; `PreciosCombustible` |
| `0008_mataro_time_defaults` | The creation and import dates of the application tables (`Escenarios`, `Ejecuciones`, `ProductosImportados`, `DestinosImportados`, `ConfiguracionesFlota`) default to Mataró time (`SYSDATETIMEOFFSET() AT TIME ZONE 'Romance Standard Time'`, summer time included) instead of the server's clock, which is UTC in the container; the date of `F001` is converted to Mataró time |
| `0009_scenario_totals` | `NumLineas` and `TotalUnidades` in `Escenarios`, filled in, together with `NumPedidos`, for existing scenarios, so `GET /scenarios` no longer adds up every line on each call; index `IX_Ejecuciones_Escenario` (`IdEscenario`, `Estado`) for the runs of a scenario; repeated fuel readings folded into one row per change of prices |

The class tables are never changed by the application. On a database restored before these migrations existed, run `alembic upgrade head` from `backend/`.
