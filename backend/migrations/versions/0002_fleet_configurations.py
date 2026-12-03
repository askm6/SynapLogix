"""Fleet configurations: the first application table, with the test fleet of the report as F001.

Homogeneous fleet (every truck equal): capacity in product units, average speed, cost per km and an optional
daily driving-hours limit. The most recent configuration is the current one.

Revision ID: 0002_fleet_configurations
Revises: 0001_class_baseline
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_fleet_configurations"
down_revision: str | Sequence[str] | None = "0001_class_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ConfiguracionesFlota",
        sa.Column("IdFlota", sa.Integer, sa.Identity(start=1, increment=1), primary_key=True),
        sa.Column("CapacidadUnidades", sa.Integer, nullable=False),
        sa.Column("VelocidadKmh", sa.Numeric(7, 2), nullable=False),
        sa.Column("CostePorKm", sa.Numeric(10, 4), nullable=False),
        sa.Column("HorasMaxConduccion", sa.Numeric(5, 2), nullable=True),
        sa.Column("FechaCreacion", sa.DateTime, nullable=False, server_default=sa.text("GETDATE()")),
        sa.CheckConstraint("CapacidadUnidades > 0", name="CK_ConfiguracionesFlota_Capacidad"),
        sa.CheckConstraint("VelocidadKmh > 0", name="CK_ConfiguracionesFlota_Velocidad"),
        sa.CheckConstraint("CostePorKm > 0", name="CK_ConfiguracionesFlota_Coste"),
        sa.CheckConstraint(
            "HorasMaxConduccion IS NULL OR HorasMaxConduccion > 0", name="CK_ConfiguracionesFlota_HorasMax"
        ),
    )
    # Test fleet of section 7.3 of the report: 60,000 units, 70 km/h, 1.10 EUR/km, no driving limit (F001).
    op.execute(
        "INSERT INTO ConfiguracionesFlota (CapacidadUnidades, VelocidadKmh, CostePorKm, HorasMaxConduccion) "
        "VALUES (60000, 70, 1.10, NULL)"
    )


def downgrade() -> None:
    op.drop_table("ConfiguracionesFlota")
