# Database

SynapLogix uses the class database **BDIADelivery** on SQL Server 2022, run locally with Docker.

| Table | Key | Content |
|-------|-----|---------|
| `Clientes` | `IdCliente` | Customers: name, tax ID (CIF), phone, email |
| `Provincias` | `IdProvincia` | Spanish provinces |
| `Destinos` | `IdDestino` | Delivery addresses with province, latitude, longitude and a `geography` point |
| `Productos` | `IdProducto` | Products: sale price, average manufacturing days, shelf-life days |
| `Pedidos` | `IdPedido` | Orders: date, customer, destination |
| `LineasPedido` | `IdPedido`, `NumeroLinea` | Order lines: product and quantity (1 to 500) |

The mapping of these tables to the application model is in [docs/data/schema-mapping.md](../docs/data/schema-mapping.md).

## Backups

Put the class backup in `database/backups/` (it is not committed):

```
database/backups/BDIADelivery_SQLServer.bak
```

The container mounts that folder read-only at `/var/opt/mssql/backup`. `backend/scripts/restore_class_db.py` restores it as `BDIADelivery` and marks the Alembic baseline as applied.

The class SQL script creates random data on every run (`NEWID()`), so the team restores the same `.bak` to work with identical data.

## Schema changes

Changes to the schema go through Alembic migrations in `backend/migrations/`. The first revision, `0001_class_baseline`, is the schema of the class script: on a database restored from the `.bak` it is only stamped as applied; on an empty database `alembic upgrade head` creates the six tables.
