"""Optimization runs and their results: Ejecuciones, Rutas, Paradas and PedidosInviables.

One row in Ejecuciones per POST /optimize, with its status and progress while it runs and its indicators
(section 7.1) when it finishes. Each run has one route per truck (Rutas), the stops of each route in visiting
order (Paradas) and the orders no truck can serve (PedidosInviables, ERR-04 and ERR-05). Deleting a run
deletes its routes, stops and infeasible orders.

Revision ID: 0003_optimization_runs
Revises: 0002_fleet_configurations
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "0003_optimization_runs"
down_revision: str | Sequence[str] | None = "0002_fleet_configurations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SECONDS = mssql.DATETIME2(precision=0)


def upgrade() -> None:
    op.create_table(
        "Ejecuciones",
        sa.Column("IdEjecucion", sa.Integer, sa.Identity(start=1, increment=1), primary_key=True),
        sa.Column("IdEscenario", sa.String(20), nullable=False),
        sa.Column("IdFlota", sa.Integer, sa.ForeignKey("ConfiguracionesFlota.IdFlota", name="FK_Ejecuciones_Flota"),
                  nullable=False),
        sa.Column("Algoritmo", sa.String(20), nullable=False),
        sa.Column("LimiteTiempoS", sa.Integer, nullable=False),
        sa.Column("Estado", sa.String(10), nullable=False, server_default="queued"),
        sa.Column("Progreso", sa.Numeric(4, 3), nullable=False, server_default="0"),
        sa.Column("Mensaje", sa.String(30), nullable=True),
        sa.Column("NumCamiones", sa.Integer, nullable=True),
        sa.Column("KmTotales", sa.Numeric(12, 1), nullable=True),
        sa.Column("CosteTotal", sa.Numeric(14, 2), nullable=True),
        sa.Column("HorasTotales", sa.Numeric(12, 1), nullable=True),
        sa.Column("FactorCargaMedio", sa.Numeric(4, 3), nullable=True),
        sa.Column("MargenCaducidadMedioH", sa.Numeric(10, 1), nullable=True),
        sa.Column("PedidosServidos", sa.Integer, nullable=True),
        sa.Column("NumPedidosInviables", sa.Integer, nullable=True),
        sa.Column("CotaInferiorCamiones", sa.Integer, nullable=True),
        sa.Column("TiempoCalculoS", sa.Numeric(10, 3), nullable=True),
        sa.Column("ErroresValidacion", sa.NVARCHAR(None), nullable=True),
        sa.Column("Error", sa.NVARCHAR(400), nullable=True),
        sa.Column("FechaCreacion", SECONDS, nullable=False, server_default=sa.text("SYSDATETIME()")),
        sa.CheckConstraint("Algoritmo IN ('clarke_wright', 'ortools', 'metaheuristic')", name="CK_Ejecuciones_Algoritmo"),
        sa.CheckConstraint("LimiteTiempoS > 0", name="CK_Ejecuciones_Limite"),
        sa.CheckConstraint("Estado IN ('queued', 'running', 'done', 'failed')", name="CK_Ejecuciones_Estado"),
        sa.CheckConstraint("Progreso BETWEEN 0 AND 1", name="CK_Ejecuciones_Progreso"),
        sa.CheckConstraint(
            "Mensaje IS NULL OR Mensaje IN ('fallback_reference', 'approximate_distances')", name="CK_Ejecuciones_Mensaje"
        ),
    )
    op.create_table(
        "Rutas",
        sa.Column("IdRuta", sa.Integer, sa.Identity(start=1, increment=1), primary_key=True),
        sa.Column("IdEjecucion", sa.Integer,
                  sa.ForeignKey("Ejecuciones.IdEjecucion", name="FK_Rutas_Ejecucion", ondelete="CASCADE"), nullable=False),
        sa.Column("NumeroCamion", sa.SmallInteger, nullable=False),
        sa.Column("Km", sa.Numeric(10, 1), nullable=False),
        sa.Column("DuracionH", sa.Numeric(10, 1), nullable=False),
        sa.Column("Unidades", sa.Integer, nullable=False),
        sa.Column("FactorCarga", sa.Numeric(4, 3), nullable=False),
        sa.Column("Salida", SECONDS, nullable=False),
        sa.Column("Regreso", SECONDS, nullable=False),
        sa.UniqueConstraint("IdEjecucion", "NumeroCamion", name="UQ_Rutas_Camion"),
        sa.CheckConstraint("NumeroCamion > 0", name="CK_Rutas_Camion"),
        sa.CheckConstraint("FactorCarga BETWEEN 0 AND 1", name="CK_Rutas_FactorCarga"),
        sa.CheckConstraint("Regreso >= Salida", name="CK_Rutas_Regreso"),
    )
    op.create_table(
        "Paradas",
        sa.Column("IdRuta", sa.Integer, sa.ForeignKey("Rutas.IdRuta", name="FK_Paradas_Ruta", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("Orden", sa.SmallInteger, primary_key=True, autoincrement=False),
        sa.Column("IdPedido", sa.BigInteger, sa.ForeignKey("Pedidos.IdPedido", name="FK_Paradas_Pedido"), nullable=False),
        sa.Column("IdDestino", sa.Integer, sa.ForeignKey("Destinos.IdDestino", name="FK_Paradas_Destino"), nullable=False),
        sa.Column("LlegadaEstimada", SECONDS, nullable=False),
        sa.Column("MargenCaducidadH", sa.Numeric(10, 1), nullable=False),
        sa.CheckConstraint("Orden > 0", name="CK_Paradas_Orden"),
    )
    op.create_table(
        "PedidosInviables",
        sa.Column("IdEjecucion", sa.Integer,
                  sa.ForeignKey("Ejecuciones.IdEjecucion", name="FK_PedidosInviables_Ejecucion", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("IdPedido", sa.BigInteger, sa.ForeignKey("Pedidos.IdPedido", name="FK_PedidosInviables_Pedido"),
                  primary_key=True),
        sa.Column("Motivo", sa.String(20), nullable=False),
        sa.Column("Unidades", sa.Integer, nullable=False),
        sa.CheckConstraint("Motivo IN ('does_not_fit', 'would_expire')", name="CK_PedidosInviables_Motivo"),
    )


def downgrade() -> None:
    op.drop_table("PedidosInviables")
    op.drop_table("Paradas")
    op.drop_table("Rutas")
    op.drop_table("Ejecuciones")
