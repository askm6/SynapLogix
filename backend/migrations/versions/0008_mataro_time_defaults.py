"""Default timestamps in Mataró time, like the ones the application writes (DEC-11).

The application stores every timestamp in Mataró local time (app/core/clock.py), but the columns' defaults
were SYSDATETIME()/GETDATE(), the clock of the SQL Server container, which runs in UTC: a row inserted
without the application (by a migration, or by hand) got a time 1 or 2 hours behind. The defaults now convert
the server's time to Europe/Madrid ('Romance Standard Time' in SQL Server, with summer time), and the test
fleet F001, inserted by migration 0002 with GETDATE(), gets its creation time converted.

Revision ID: 0008_mataro_time_defaults
Revises: 0007_fuel_costs
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0008_mataro_time_defaults"
down_revision: str | Sequence[str] | None = "0007_fuel_costs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MATARO = "SYSDATETIMEOFFSET() AT TIME ZONE 'Romance Standard Time'"
COLUMNS = {  # table, column: (SQL type, previous default)
    ("Escenarios", "FechaCreacion"): ("datetime2(0)", "SYSDATETIME()"),
    ("Ejecuciones", "FechaCreacion"): ("datetime2(0)", "SYSDATETIME()"),
    ("ProductosImportados", "FechaImportacion"): ("datetime2(0)", "SYSDATETIME()"),
    ("DestinosImportados", "FechaImportacion"): ("datetime2(0)", "SYSDATETIME()"),
    ("ConfiguracionesFlota", "FechaCreacion"): ("datetime", "GETDATE()"),
}


def _set_default(table: str, column: str, expression: str) -> None:
    """Replaces the column's default constraint (named by SQL Server or by us) with DF_<table>_<column>."""
    op.execute(
        f"DECLARE @df sysname = (SELECT d.name FROM sys.default_constraints d JOIN sys.columns c "
        f"ON c.default_object_id = d.object_id WHERE c.object_id = OBJECT_ID('{table}') AND c.name = '{column}'); "
        f"IF @df IS NOT NULL BEGIN DECLARE @sql nvarchar(300) = N'ALTER TABLE {table} DROP CONSTRAINT ' "
        f"+ QUOTENAME(@df); EXEC sp_executesql @sql END"
    )
    op.execute(f"ALTER TABLE {table} ADD CONSTRAINT DF_{table}_{column} DEFAULT ({expression}) FOR {column}")


def upgrade() -> None:
    for (table, column), (sql_type, _) in COLUMNS.items():
        _set_default(table, column, f"CONVERT({sql_type}, {MATARO})")
    # F001 was inserted by migration 0002 with GETDATE(): UTC.
    op.execute(
        "UPDATE ConfiguracionesFlota SET FechaCreacion = "
        "CONVERT(datetime, CONVERT(datetime2(0), FechaCreacion) AT TIME ZONE 'UTC' AT TIME ZONE 'Romance Standard Time') "
        "WHERE IdFlota = 1"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE ConfiguracionesFlota SET FechaCreacion = CONVERT(datetime, "
        "CONVERT(datetime2(0), FechaCreacion) AT TIME ZONE 'Romance Standard Time' AT TIME ZONE 'UTC') WHERE IdFlota = 1"
    )
    for (table, column), (_, previous) in COLUMNS.items():
        _set_default(table, column, previous)
