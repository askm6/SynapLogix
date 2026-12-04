"""Fuel: the fleet's diesel consumption replaces its cost per km, runs keep their fuel and money figures, and
the fuel prices of Mataró are saved.

- ConfiguracionesFlota: ConsumoLitros100Km (L of diesel per 100 km, every truck alike) replaces CostePorKm.
  The cost per km now comes from the consumption and the diesel price in Mataró when a run is made. Existing
  configurations get 32 L/100 km, the average of a refrigerated articulated truck in long-haul transport.
- Ejecuciones: consumption, diesel price (and whether it was live, the last saved one or the reference),
  litres, sales of the orders served and of the infeasible ones, and profit (sales - fuel cost). Runs made
  before keep these empty.
- Rutas: litres, fuel cost and sales of each truck.
- PreciosCombustible: each publication of the ministry's prices that the API reads.

Revision ID: 0007_fuel_costs
Revises: 0006_scenario_sequences
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "0007_fuel_costs"
down_revision: str | Sequence[str] | None = "0006_scenario_sequences"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SECONDS = mssql.DATETIME2(precision=0)
DEFAULT_CONSUMPTION = 32


def upgrade() -> None:
    op.add_column("ConfiguracionesFlota", sa.Column(
        "ConsumoLitros100Km", sa.Numeric(5, 2), nullable=False,
        server_default=sa.text(str(DEFAULT_CONSUMPTION)),
    ))
    op.create_check_constraint("CK_ConfiguracionesFlota_Consumo", "ConfiguracionesFlota",
                               "ConsumoLitros100Km > 0 AND ConsumoLitros100Km <= 100")
    op.drop_constraint("CK_ConfiguracionesFlota_Coste", "ConfiguracionesFlota", type_="check")
    op.drop_column("ConfiguracionesFlota", "CostePorKm")
    # The default only filled the existing rows; new ones always state their consumption.
    op.execute(
        "DECLARE @df sysname = (SELECT d.name FROM sys.default_constraints d JOIN sys.columns c "
        "ON c.default_object_id = d.object_id WHERE c.object_id = OBJECT_ID('ConfiguracionesFlota') "
        "AND c.name = 'ConsumoLitros100Km'); "
        "DECLARE @sql nvarchar(300) = N'ALTER TABLE ConfiguracionesFlota DROP CONSTRAINT ' + QUOTENAME(@df); "
        "EXEC sp_executesql @sql"
    )

    for name, type_ in (("ConsumoLitros100Km", sa.Numeric(5, 2)), ("PrecioGasoleo", sa.Numeric(6, 3)),
                        ("OrigenPrecio", sa.String(10)), ("LitrosCombustible", sa.Numeric(12, 1)),
                        ("Ingresos", sa.Numeric(16, 2)), ("IngresosPerdidos", sa.Numeric(16, 2)),
                        ("Beneficio", sa.Numeric(16, 2))):
        op.add_column("Ejecuciones", sa.Column(name, type_, nullable=True))
    op.create_check_constraint("CK_Ejecuciones_OrigenPrecio", "Ejecuciones",
                               "OrigenPrecio IS NULL OR OrigenPrecio IN ('live', 'stale', 'reference')")
    for name, type_ in (("LitrosCombustible", sa.Numeric(10, 1)), ("CosteCombustible", sa.Numeric(12, 2)),
                        ("Ingresos", sa.Numeric(14, 2))):
        op.add_column("Rutas", sa.Column(name, type_, nullable=True))

    op.create_table(
        "PreciosCombustible",
        sa.Column("IdLectura", sa.Integer, sa.Identity(start=1, increment=1), primary_key=True),
        sa.Column("Municipio", sa.Unicode(100), nullable=False),
        sa.Column("FechaFuente", SECONDS, nullable=True),
        sa.Column("FechaLectura", SECONDS, nullable=False),
        sa.Column("NumEstaciones", sa.Integer, nullable=False),
        sa.Column("Precios", sa.UnicodeText, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("PreciosCombustible")
    for name in ("LitrosCombustible", "CosteCombustible", "Ingresos"):
        op.drop_column("Rutas", name)
    op.drop_constraint("CK_Ejecuciones_OrigenPrecio", "Ejecuciones", type_="check")
    for name in ("ConsumoLitros100Km", "PrecioGasoleo", "OrigenPrecio", "LitrosCombustible", "Ingresos",
                 "IngresosPerdidos", "Beneficio"):
        op.drop_column("Ejecuciones", name)
    # Back to a cost per km: the consumption at the reference diesel price (1.45 EUR/L).
    op.add_column("ConfiguracionesFlota", sa.Column("CostePorKm", sa.Numeric(10, 4), nullable=True))
    op.execute("UPDATE ConfiguracionesFlota SET CostePorKm = ConsumoLitros100Km / 100 * 1.45")
    op.alter_column("ConfiguracionesFlota", "CostePorKm", existing_type=sa.Numeric(10, 4), nullable=False)
    op.create_check_constraint("CK_ConfiguracionesFlota_Coste", "ConfiguracionesFlota", "CostePorKm > 0")
    op.drop_constraint("CK_ConfiguracionesFlota_Consumo", "ConfiguracionesFlota", type_="check")
    op.drop_column("ConfiguracionesFlota", "ConsumoLitros100Km")
