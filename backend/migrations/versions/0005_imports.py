"""Imports (RF-01 to RF-03): imported products and destinations, and text identifiers for scenario orders.

- ProductosImportados and DestinosImportados hold the rows of POST /products/import and
  /destinations/import. The catalog of the API is the class catalog plus these rows; an imported row with the
  identifier of a class row replaces it in the catalog, so the class tables are never changed.
- Imported scenarios (POST /orders/import) bring their own order, customer, destination and product
  identifiers (text, "ORD-17", "C001", "D001", "P001"). PedidosEscenario and LineasPedidoEscenario are rebuilt
  with text identifiers: IdPedido replaces NumeroPedido (generated orders become "ORD0001", ...), Orden keeps
  the order of the orders, and IdCliente, IdDestino and IdProducto are text without foreign keys, because they
  may point to the class catalog or to imported rows (the API checks them on import).
- Paradas.IdDestino becomes text for the same reason.

Revision ID: 0005_imports
Revises: 0004_scenarios
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "0005_imports"
down_revision: str | Sequence[str] | None = "0004_scenarios"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SECONDS = mssql.DATETIME2(precision=0)
ID = sa.String(20)


def _scenario_tables() -> None:
    op.create_table(
        "PedidosEscenario",
        sa.Column("IdEscenario", sa.String(20),
                  sa.ForeignKey("Escenarios.IdEscenario", name="FK_PedidosEscenario_Escenario", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("IdPedido", ID, primary_key=True),
        sa.Column("Orden", sa.Integer, nullable=False),
        sa.Column("FechaPedido", sa.Date, nullable=False),
        sa.Column("IdCliente", ID, nullable=False),
        sa.Column("IdDestino", ID, nullable=False),
        sa.UniqueConstraint("IdEscenario", "Orden", name="UQ_PedidosEscenario_Orden"),
        sa.CheckConstraint("Orden > 0", name="CK_PedidosEscenario_Orden"),
    )
    op.create_table(
        "LineasPedidoEscenario",
        sa.Column("IdEscenario", sa.String(20), primary_key=True),
        sa.Column("IdPedido", ID, primary_key=True),
        sa.Column("NumeroLinea", sa.SmallInteger, primary_key=True, autoincrement=False),
        sa.Column("IdProducto", ID, nullable=False),
        sa.Column("Cantidad", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(["IdEscenario", "IdPedido"], ["PedidosEscenario.IdEscenario", "PedidosEscenario.IdPedido"],
                                name="FK_LineasPedidoEscenario_Pedido", ondelete="CASCADE"),
        sa.CheckConstraint("NumeroLinea > 0", name="CK_LineasPedidoEscenario_Linea"),
        sa.CheckConstraint("Cantidad > 0", name="CK_LineasPedidoEscenario_Cantidad"),
    )


def upgrade() -> None:
    op.create_table(
        "ProductosImportados",
        sa.Column("IdProducto", ID, primary_key=True),
        sa.Column("Nombre", sa.Unicode(150), nullable=False),
        sa.Column("PrecioVenta", sa.Numeric(10, 2), nullable=False),
        sa.Column("TiempoFabricacionMedioDias", sa.Integer, nullable=False),
        sa.Column("CaducidadDias", sa.Integer, nullable=False),
        sa.Column("FechaImportacion", SECONDS, nullable=False, server_default=sa.text("SYSDATETIME()")),
        sa.CheckConstraint("PrecioVenta >= 0", name="CK_ProductosImportados_Precio"),
        sa.CheckConstraint("TiempoFabricacionMedioDias >= 0", name="CK_ProductosImportados_Fabricacion"),
        sa.CheckConstraint("CaducidadDias > 0", name="CK_ProductosImportados_Caducidad"),
    )
    op.create_table(
        "DestinosImportados",
        sa.Column("IdDestino", ID, primary_key=True),
        sa.Column("Nombre", sa.Unicode(200), nullable=False),
        sa.Column("Latitud", sa.Numeric(10, 7), nullable=False),
        sa.Column("Longitud", sa.Numeric(10, 7), nullable=False),
        sa.Column("KmDesdeMataro", sa.Numeric(10, 1), nullable=True),
        sa.Column("FechaImportacion", SECONDS, nullable=False, server_default=sa.text("SYSDATETIME()")),
        sa.CheckConstraint("IdDestino <> 'D000'", name="CK_DestinosImportados_Deposito"),
        sa.CheckConstraint("Latitud BETWEEN -90 AND 90 AND Longitud BETWEEN -180 AND 180",
                           name="CK_DestinosImportados_Coordenadas"),
        sa.CheckConstraint("KmDesdeMataro IS NULL OR KmDesdeMataro >= 0", name="CK_DestinosImportados_Km"),
    )

    # Rebuild the scenario order tables with text identifiers, keeping their rows. SELECT INTO copies the data
    # without constraints, so the new tables can take the constraint names of the old ones.
    op.execute(
        "SELECT IdEscenario, 'ORD' + RIGHT('0000' + CAST(NumeroPedido AS varchar(10)), 4) AS IdPedido, "
        "NumeroPedido AS Orden, FechaPedido, CAST(IdCliente AS varchar(20)) AS IdCliente, "
        "CAST(IdDestino AS varchar(20)) AS IdDestino INTO tmp_PedidosEscenario FROM PedidosEscenario"
    )
    op.execute(
        "SELECT IdEscenario, 'ORD' + RIGHT('0000' + CAST(NumeroPedido AS varchar(10)), 4) AS IdPedido, NumeroLinea, "
        "CAST(IdProducto AS varchar(20)) AS IdProducto, Cantidad INTO tmp_LineasPedidoEscenario "
        "FROM LineasPedidoEscenario"
    )
    op.drop_table("LineasPedidoEscenario")
    op.drop_table("PedidosEscenario")
    _scenario_tables()
    op.execute("INSERT INTO PedidosEscenario SELECT IdEscenario, IdPedido, Orden, FechaPedido, IdCliente, IdDestino "
               "FROM tmp_PedidosEscenario")
    op.execute("INSERT INTO LineasPedidoEscenario SELECT IdEscenario, IdPedido, NumeroLinea, IdProducto, Cantidad "
               "FROM tmp_LineasPedidoEscenario")
    op.drop_table("tmp_LineasPedidoEscenario")
    op.drop_table("tmp_PedidosEscenario")

    op.drop_constraint("FK_Paradas_Destino", "Paradas", type_="foreignkey")
    op.alter_column("Paradas", "IdDestino", existing_type=sa.Integer, type_=ID, existing_nullable=False)


def downgrade() -> None:
    # Imported scenarios and catalog rows cannot be represented with integer identifiers: they are removed.
    op.execute("DELETE FROM Escenarios WHERE Origen = 'imported'")
    op.execute("DELETE FROM Paradas WHERE TRY_CAST(IdDestino AS int) IS NULL")
    op.alter_column("Paradas", "IdDestino", existing_type=ID, type_=sa.Integer, existing_nullable=False)
    op.create_foreign_key("FK_Paradas_Destino", "Paradas", "Destinos", ["IdDestino"], ["IdDestino"])

    op.execute(
        "SELECT p.IdEscenario, p.Orden AS NumeroPedido, p.FechaPedido, CAST(p.IdCliente AS int) AS IdCliente, "
        "CAST(p.IdDestino AS int) AS IdDestino INTO tmp_PedidosEscenario FROM PedidosEscenario p"
    )
    op.execute(
        "SELECT l.IdEscenario, p.Orden AS NumeroPedido, l.NumeroLinea, CAST(l.IdProducto AS int) AS IdProducto, "
        "l.Cantidad INTO tmp_LineasPedidoEscenario FROM LineasPedidoEscenario l "
        "JOIN PedidosEscenario p ON p.IdEscenario = l.IdEscenario AND p.IdPedido = l.IdPedido"
    )
    op.drop_table("LineasPedidoEscenario")
    op.drop_table("PedidosEscenario")
    op.create_table(
        "PedidosEscenario",
        sa.Column("IdEscenario", sa.String(20),
                  sa.ForeignKey("Escenarios.IdEscenario", name="FK_PedidosEscenario_Escenario", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("NumeroPedido", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("FechaPedido", sa.Date, nullable=False),
        sa.Column("IdCliente", sa.Integer, sa.ForeignKey("Clientes.IdCliente", name="FK_PedidosEscenario_Cliente"),
                  nullable=False),
        sa.Column("IdDestino", sa.Integer, sa.ForeignKey("Destinos.IdDestino", name="FK_PedidosEscenario_Destino"),
                  nullable=False),
        sa.CheckConstraint("NumeroPedido > 0", name="CK_PedidosEscenario_Numero"),
    )
    op.create_table(
        "LineasPedidoEscenario",
        sa.Column("IdEscenario", sa.String(20), primary_key=True),
        sa.Column("NumeroPedido", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("NumeroLinea", sa.SmallInteger, primary_key=True, autoincrement=False),
        sa.Column("IdProducto", sa.Integer,
                  sa.ForeignKey("Productos.IdProducto", name="FK_LineasPedidoEscenario_Producto"), nullable=False),
        sa.Column("Cantidad", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(["IdEscenario", "NumeroPedido"],
                                ["PedidosEscenario.IdEscenario", "PedidosEscenario.NumeroPedido"],
                                name="FK_LineasPedidoEscenario_Pedido", ondelete="CASCADE"),
        sa.CheckConstraint("NumeroLinea > 0", name="CK_LineasPedidoEscenario_Linea"),
        sa.CheckConstraint("Cantidad > 0", name="CK_LineasPedidoEscenario_Cantidad"),
    )
    op.execute("INSERT INTO PedidosEscenario SELECT * FROM tmp_PedidosEscenario")
    op.execute("INSERT INTO LineasPedidoEscenario SELECT * FROM tmp_LineasPedidoEscenario")
    op.drop_table("tmp_LineasPedidoEscenario")
    op.drop_table("tmp_PedidosEscenario")
    op.drop_table("DestinosImportados")
    op.drop_table("ProductosImportados")
