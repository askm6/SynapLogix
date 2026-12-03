"""Class database baseline: the six tables of the BDIADelivery script, without its random data.

On a database restored from the class .bak this revision is only stamped (the tables already exist);
on an empty database `alembic upgrade head` creates them with the same columns, keys and checks.

Revision ID: 0001_class_baseline
Revises:
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001_class_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# DDL copied from the class script (Scripts/SQLServer.txt), so both ways of creating the schema agree.
TABLES = [
    """CREATE TABLE Clientes (
        IdCliente INT IDENTITY(1,1) PRIMARY KEY,
        Nombre VARCHAR(150) NOT NULL,
        CIF VARCHAR(20) UNIQUE,
        Telefono VARCHAR(20),
        Email VARCHAR(150)
    )""",
    """CREATE TABLE Provincias (
        IdProvincia INT IDENTITY(1,1) PRIMARY KEY,
        Nombre VARCHAR(150) NOT NULL
    )""",
    """CREATE TABLE Destinos (
        IdDestino INT IDENTITY(1,1) PRIMARY KEY,
        Direccion VARCHAR(200) NOT NULL,
        Ciudad VARCHAR(100) NOT NULL,
        IdProvincia INT,
        Pais VARCHAR(50) NOT NULL,
        CodigoPostal VARCHAR(10),
        Latitud DECIMAL(10,7),
        Longitud DECIMAL(10,7),
        Coordenadas GEOGRAPHY NOT NULL,
        CONSTRAINT FK_Destinos_Provincias FOREIGN KEY (IdProvincia) REFERENCES Provincias(IdProvincia)
    )""",
    """CREATE TABLE Productos (
        IdProducto INT IDENTITY(1,1) PRIMARY KEY,
        Nombre VARCHAR(150) NOT NULL,
        PrecioVenta DECIMAL(10,2) NOT NULL,
        TiempoFabricacionMedioDias INT NOT NULL CHECK (TiempoFabricacionMedioDias >= 0),
        CaducidadDias INT NOT NULL CHECK (CaducidadDias > 0)
    )""",
    """CREATE TABLE Pedidos (
        IdPedido BIGINT IDENTITY(1,1) PRIMARY KEY,
        FechaPedido DATETIME NOT NULL DEFAULT GETDATE(),
        IdCliente INT NOT NULL,
        IdDestino INT NOT NULL,
        CONSTRAINT FK_Pedidos_Clientes FOREIGN KEY (IdCliente) REFERENCES Clientes(IdCliente),
        CONSTRAINT FK_Pedidos_Destinos FOREIGN KEY (IdDestino) REFERENCES Destinos(IdDestino)
    )""",
    """CREATE TABLE LineasPedido (
        IdPedido BIGINT NOT NULL,
        NumeroLinea SMALLINT NOT NULL,
        IdProducto INT NOT NULL,
        Cantidad SMALLINT NOT NULL CHECK (Cantidad BETWEEN 1 AND 500),
        PRIMARY KEY (IdPedido, NumeroLinea),
        CONSTRAINT FK_LineasPedido_Pedido FOREIGN KEY (IdPedido) REFERENCES Pedidos(IdPedido),
        CONSTRAINT FK_LineasPedido_Producto FOREIGN KEY (IdProducto) REFERENCES Productos(IdProducto)
    )""",
]


def upgrade() -> None:
    for ddl in TABLES:
        op.execute(ddl)


def downgrade() -> None:
    for table in ("LineasPedido", "Pedidos", "Productos", "Destinos", "Provincias", "Clientes"):
        op.drop_table(table)
