"""Scenario totals stored once, an index for the runs of a scenario, and fuel readings without repeats.

- A generated or imported scenario never changes after it is created, but GET /scenarios added up the lines
  of every scenario on each call (a 500,000-line scenario made the list take over 100 ms, and it grew with
  every scenario). Its totals are now written when it is created: NumPedidos (already the number of orders of
  a generated scenario), NumLineas and TotalUnidades. The class scenario BDIA keeps counting the class tables,
  which never change and are small.
- IX_Ejecuciones_Escenario: the runs of a scenario (deleting it cascades to them; it cannot be deleted while
  one is queued or running) are found without reading the whole table.
- The ministry's service dates each answer with the time of the request, so every reading was saved as a new
  row even when no price had changed. A row is now saved only when the prices change (app/services/
  fuel_prices.py); the repeats already saved are folded into the first row of each run of identical prices,
  whose FechaLectura becomes the last time they were read. The repeats removed are not restored on downgrade.

Revision ID: 0009_scenario_totals
Revises: 0008_mataro_time_defaults
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0009_scenario_totals"
down_revision: str | Sequence[str] | None = "0008_mataro_time_defaults"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE Escenarios ADD NumLineas int NULL, TotalUnidades bigint NULL")
    op.execute(
        "UPDATE e SET NumPedidos = ISNULL(o.n, 0), NumLineas = ISNULL(l.n, 0), TotalUnidades = ISNULL(l.u, 0) "
        "FROM Escenarios e "
        "LEFT JOIN (SELECT IdEscenario, COUNT(*) AS n FROM PedidosEscenario GROUP BY IdEscenario) o "
        "ON o.IdEscenario = e.IdEscenario "
        "LEFT JOIN (SELECT IdEscenario, COUNT(*) AS n, SUM(CAST(Cantidad AS bigint)) AS u "
        "FROM LineasPedidoEscenario GROUP BY IdEscenario) l ON l.IdEscenario = e.IdEscenario "
        "WHERE e.Origen <> 'class'"
    )
    op.execute("CREATE INDEX IX_Ejecuciones_Escenario ON Ejecuciones (IdEscenario, Estado)")
    # Fold each run of consecutive identical readings into its first row.
    op.execute(
        "WITH marked AS ("
        "  SELECT IdLectura, FechaLectura, CASE WHEN LAG(Precios) OVER (ORDER BY IdLectura) = Precios "
        "    AND LAG(NumEstaciones) OVER (ORDER BY IdLectura) = NumEstaciones "
        "    AND LAG(Municipio) OVER (ORDER BY IdLectura) = Municipio THEN 0 ELSE 1 END AS starts "
        "  FROM PreciosCombustible), "
        "grouped AS ("
        "  SELECT IdLectura, FechaLectura, SUM(starts) OVER (ORDER BY IdLectura ROWS UNBOUNDED PRECEDING) AS run "
        "  FROM marked), "
        "runs AS (SELECT run, MIN(IdLectura) AS first_id, MAX(FechaLectura) AS last_read FROM grouped GROUP BY run) "
        "SELECT g.IdLectura, r.first_id, r.last_read INTO #folded FROM grouped g JOIN runs r ON r.run = g.run"
    )
    op.execute(
        "UPDATE p SET FechaLectura = f.last_read FROM PreciosCombustible p "
        "JOIN #folded f ON f.IdLectura = p.IdLectura WHERE f.IdLectura = f.first_id"
    )
    op.execute(
        "DELETE p FROM PreciosCombustible p JOIN #folded f ON f.IdLectura = p.IdLectura WHERE f.IdLectura <> f.first_id"
    )
    op.execute("DROP TABLE #folded")


def downgrade() -> None:
    op.execute("DROP INDEX IX_Ejecuciones_Escenario ON Ejecuciones")
    op.execute("UPDATE Escenarios SET NumPedidos = NULL WHERE Origen = 'imported'")
    op.execute("ALTER TABLE Escenarios DROP COLUMN NumLineas, TotalUnidades")
