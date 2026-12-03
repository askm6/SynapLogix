"""SQLAlchemy models of the class database BDIADelivery, exactly as its SQL Server script defines it.

Table and column names stay in Spanish, as in the source; the translation to the API contract (snake_case
English, see docs/data/schema-mapping.md and frontend/README.md) belongs to the API layer.

`Destinos.Coordenadas` is a SQL Server `geography` point with no SQLAlchemy type. It is declared with a
placeholder type so the column exists in the metadata, but it is not loaded with the row (`deferred`); use
`Latitud` and `Longitud`, or `Coordenadas.Lat` / `.Long` in SQL.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, deferred, mapped_column, relationship
from sqlalchemy.types import UserDefinedType


class Geography(UserDefinedType[object]):
    """SQL Server `geography` (only its DDL name; values are read through Latitud/Longitud)."""

    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "GEOGRAPHY"


class Base(DeclarativeBase):
    pass


class Cliente(Base):
    __tablename__ = "Clientes"

    IdCliente: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    Nombre: Mapped[str] = mapped_column(String(150))
    CIF: Mapped[str | None] = mapped_column(String(20), unique=True)
    Telefono: Mapped[str | None] = mapped_column(String(20))
    Email: Mapped[str | None] = mapped_column(String(150))


class Provincia(Base):
    __tablename__ = "Provincias"

    IdProvincia: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    Nombre: Mapped[str] = mapped_column(String(150))


class Destino(Base):
    __tablename__ = "Destinos"

    IdDestino: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    Direccion: Mapped[str] = mapped_column(String(200))
    Ciudad: Mapped[str] = mapped_column(String(100))
    IdProvincia: Mapped[int | None] = mapped_column(ForeignKey("Provincias.IdProvincia", name="FK_Destinos_Provincias"))
    Pais: Mapped[str] = mapped_column(String(50))
    CodigoPostal: Mapped[str | None] = mapped_column(String(10))
    Latitud: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    Longitud: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    Coordenadas: Mapped[object] = deferred(mapped_column(Geography(), nullable=False))

    provincia: Mapped[Provincia | None] = relationship()


class Producto(Base):
    __tablename__ = "Productos"
    __table_args__ = (
        CheckConstraint("TiempoFabricacionMedioDias >= 0"),
        CheckConstraint("CaducidadDias > 0"),
    )

    IdProducto: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    Nombre: Mapped[str] = mapped_column(String(150))
    PrecioVenta: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    TiempoFabricacionMedioDias: Mapped[int] = mapped_column(Integer)
    CaducidadDias: Mapped[int] = mapped_column(Integer)


class Pedido(Base):
    __tablename__ = "Pedidos"

    IdPedido: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    FechaPedido: Mapped[datetime] = mapped_column(DateTime, server_default=func.getdate())
    IdCliente: Mapped[int] = mapped_column(ForeignKey("Clientes.IdCliente", name="FK_Pedidos_Clientes"))
    IdDestino: Mapped[int] = mapped_column(ForeignKey("Destinos.IdDestino", name="FK_Pedidos_Destinos"))

    cliente: Mapped[Cliente] = relationship()
    destino: Mapped[Destino] = relationship()
    lineas: Mapped[list[LineaPedido]] = relationship(back_populates="pedido", order_by="LineaPedido.NumeroLinea")


class LineaPedido(Base):
    __tablename__ = "LineasPedido"
    __table_args__ = (CheckConstraint("Cantidad BETWEEN 1 AND 500"),)

    IdPedido: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("Pedidos.IdPedido", name="FK_LineasPedido_Pedido"), primary_key=True
    )
    NumeroLinea: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    IdProducto: Mapped[int] = mapped_column(ForeignKey("Productos.IdProducto", name="FK_LineasPedido_Producto"))
    Cantidad: Mapped[int] = mapped_column(SmallInteger)

    pedido: Mapped[Pedido] = relationship(back_populates="lineas")
    producto: Mapped[Producto] = relationship()


class ConfiguracionFlota(Base):
    """Fleet configurations saved from the Fleet screen (application table, migration 0002).

    Homogeneous fleet: every truck has the same capacity, average speed and cost per km. The most recent
    configuration is the current one, used by default for new optimizations.
    """

    __tablename__ = "ConfiguracionesFlota"
    __table_args__ = (
        CheckConstraint("CapacidadUnidades > 0", name="CK_ConfiguracionesFlota_Capacidad"),
        CheckConstraint("VelocidadKmh > 0", name="CK_ConfiguracionesFlota_Velocidad"),
        CheckConstraint("CostePorKm > 0", name="CK_ConfiguracionesFlota_Coste"),
        CheckConstraint(
            "HorasMaxConduccion IS NULL OR HorasMaxConduccion > 0", name="CK_ConfiguracionesFlota_HorasMax"
        ),
    )

    IdFlota: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    CapacidadUnidades: Mapped[int] = mapped_column(Integer)
    VelocidadKmh: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    CostePorKm: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    HorasMaxConduccion: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    FechaCreacion: Mapped[datetime] = mapped_column(DateTime, server_default=func.getdate())


CLASS_TABLES = [model.__tablename__ for model in (Cliente, Provincia, Destino, Producto, Pedido, LineaPedido)]
APP_TABLES = [ConfiguracionFlota.__tablename__]
