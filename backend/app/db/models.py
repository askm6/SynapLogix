"""
SQLAlchemy models of the class database BDIADelivery, exactly as its SQL Server
script defines it.

Table and column names stay in Spanish, as in the source; the translation to
the API contract (snake_case English, see docs/data/schema-mapping.md and
frontend/README.md) belongs to the API layer.

`Destinos.Coordenadas` is a SQL Server `geography` point with no SQLAlchemy
type. It is declared with a placeholder type so the column exists in the
metadata, but it is not loaded with the row (`deferred`); use `Latitud` and
`Longitud`, or `Coordenadas.Lat` / `.Long` in SQL.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Unicode,
    UnicodeText,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.mssql import DATETIME2
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    deferred,
    mapped_column,
    relationship,
)
from sqlalchemy.types import UserDefinedType


class Geography(UserDefinedType[object]):
    """
    SQL Server `geography` (only its DDL name; values are read through
    Latitud/Longitud).
    """

    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "GEOGRAPHY"


class Base(DeclarativeBase):
    pass


# Default timestamps of the application tables in Mataró time, as the
# application writes them (migration 0008,
# DEC-11): SQL Server's clock (UTC in the container) converted to
# Europe/Madrid, summer time included.
MATARO_NOW = text(
    "CONVERT(datetime2(0), SYSDATETIMEOFFSET() AT TIME ZONE 'Romance Standard"
    " Time')"
)
MATARO_NOW_DATETIME = text(
    "CONVERT(datetime, SYSDATETIMEOFFSET() AT TIME ZONE 'Romance Standard"
    " Time')"
)


class Cliente(Base):
    __tablename__ = "Clientes"

    IdCliente: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    Nombre: Mapped[str] = mapped_column(String(150))
    CIF: Mapped[str | None] = mapped_column(String(20), unique=True)
    Telefono: Mapped[str | None] = mapped_column(String(20))
    Email: Mapped[str | None] = mapped_column(String(150))


class Provincia(Base):
    __tablename__ = "Provincias"

    IdProvincia: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    Nombre: Mapped[str] = mapped_column(String(150))


class Destino(Base):
    __tablename__ = "Destinos"

    IdDestino: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    Direccion: Mapped[str] = mapped_column(String(200))
    Ciudad: Mapped[str] = mapped_column(String(100))
    IdProvincia: Mapped[int | None] = mapped_column(
        ForeignKey("Provincias.IdProvincia", name="FK_Destinos_Provincias")
    )
    Pais: Mapped[str] = mapped_column(String(50))
    CodigoPostal: Mapped[str | None] = mapped_column(String(10))
    Latitud: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    Longitud: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    Coordenadas: Mapped[object] = deferred(
        mapped_column(Geography(), nullable=False)
    )

    provincia: Mapped[Provincia | None] = relationship()


class Producto(Base):
    __tablename__ = "Productos"
    __table_args__ = (
        CheckConstraint("TiempoFabricacionMedioDias >= 0"),
        CheckConstraint("CaducidadDias > 0"),
    )

    IdProducto: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    Nombre: Mapped[str] = mapped_column(String(150))
    PrecioVenta: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    TiempoFabricacionMedioDias: Mapped[int] = mapped_column(Integer)
    CaducidadDias: Mapped[int] = mapped_column(Integer)


class Pedido(Base):
    __tablename__ = "Pedidos"

    IdPedido: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    FechaPedido: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.getdate()
    )
    IdCliente: Mapped[int] = mapped_column(
        ForeignKey("Clientes.IdCliente", name="FK_Pedidos_Clientes")
    )
    IdDestino: Mapped[int] = mapped_column(
        ForeignKey("Destinos.IdDestino", name="FK_Pedidos_Destinos")
    )

    cliente: Mapped[Cliente] = relationship()
    destino: Mapped[Destino] = relationship()
    lineas: Mapped[list[LineaPedido]] = relationship(
        back_populates="pedido", order_by="LineaPedido.NumeroLinea"
    )


class LineaPedido(Base):
    __tablename__ = "LineasPedido"
    __table_args__ = (CheckConstraint("Cantidad BETWEEN 1 AND 500"),)

    IdPedido: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("Pedidos.IdPedido", name="FK_LineasPedido_Pedido"),
        primary_key=True,
    )
    NumeroLinea: Mapped[int] = mapped_column(
        SmallInteger, primary_key=True, autoincrement=False
    )
    IdProducto: Mapped[int] = mapped_column(
        ForeignKey("Productos.IdProducto", name="FK_LineasPedido_Producto")
    )
    Cantidad: Mapped[int] = mapped_column(SmallInteger)

    pedido: Mapped[Pedido] = relationship(back_populates="lineas")
    producto: Mapped[Producto] = relationship()


class ConfiguracionFlota(Base):
    """
    Fleet configurations saved from the Fleet screen (application table,
    migration 0002).

    Homogeneous fleet: every truck has the same capacity, average speed and
    cost per km. The most recent configuration is the current one, used by
    default for new optimizations.
    """

    __tablename__ = "ConfiguracionesFlota"
    __table_args__ = (
        CheckConstraint(
            "CapacidadUnidades > 0", name="CK_ConfiguracionesFlota_Capacidad"
        ),
        CheckConstraint(
            "VelocidadKmh > 0", name="CK_ConfiguracionesFlota_Velocidad"
        ),
        CheckConstraint(
            "ConsumoLitros100Km > 0 AND ConsumoLitros100Km <= 100",
            name="CK_ConfiguracionesFlota_Consumo",
        ),
        CheckConstraint(
            "HorasMaxConduccion IS NULL OR HorasMaxConduccion > 0",
            name="CK_ConfiguracionesFlota_HorasMax",
        ),
    )

    IdFlota: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    CapacidadUnidades: Mapped[int] = mapped_column(Integer)
    VelocidadKmh: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    ConsumoLitros100Km: Mapped[Decimal] = mapped_column(
        Numeric(5, 2)
    )  # diesel, every truck alike (migration 0007)
    HorasMaxConduccion: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    FechaCreacion: Mapped[datetime] = mapped_column(
        DateTime, server_default=MATARO_NOW_DATETIME
    )


# Date-times of runs, routes and stops, to the second (naive ISO in the API).
SECONDS = DATETIME2(precision=0)


class Escenario(Base):
    """
    A scenario (migration 0004): the class orders (BDIA, origin "class"), a
    generated one (GEN0001, ..., origin "generated", with its parameters and
    seed) or an imported one (IMP0001, ..., origin "imported"). Deleting one
    deletes its orders and its runs.

    A scenario never changes once created, so its totals are written then
    (migration 0009): NumPedidos (for a generated scenario, also the parameter
    of the generator), NumLineas and TotalUnidades. They stay NULL for BDIA,
    whose totals are counted from the class tables.
    """

    __tablename__ = "Escenarios"
    __table_args__ = (
        CheckConstraint(
            "Tipo IN ('training', 'real')", name="CK_Escenarios_Tipo"
        ),
        CheckConstraint(
            "Origen IN ('class', 'generated', 'imported')",
            name="CK_Escenarios_Origen",
        ),
        CheckConstraint(
            "Origen <> 'generated' OR (Semilla >= 0 AND NumPedidos > 0 AND"
            " MediaLineas > 0 AND MaxUnidades > 0)",
            name="CK_Escenarios_Generado",
        ),
    )

    IdEscenario: Mapped[str] = mapped_column(String(20), primary_key=True)
    Nombre: Mapped[str] = mapped_column(Unicode(150))
    Tipo: Mapped[str] = mapped_column(String(10))
    Origen: Mapped[str] = mapped_column(String(10))
    Semilla: Mapped[int | None] = mapped_column(Integer)
    NumPedidos: Mapped[int | None] = mapped_column(Integer)
    MediaLineas: Mapped[int | None] = mapped_column(Integer)
    MaxUnidades: Mapped[int | None] = mapped_column(Integer)
    FechaCreacion: Mapped[datetime] = mapped_column(
        SECONDS, server_default=MATARO_NOW
    )
    NumLineas: Mapped[int | None] = mapped_column(Integer)
    TotalUnidades: Mapped[int | None] = mapped_column(BigInteger)


class PedidoEscenario(Base):
    """
    An order of a generated or imported scenario (the orders of BDIA stay in
    Pedidos). Identifiers are text (migration 0005): "ORD0001" for generated
    orders, the file's own for imported ones; the customer, destination and
    product identifiers are checked by the API, as they may be class or
    imported rows.
    """

    __tablename__ = "PedidosEscenario"
    __table_args__ = (
        UniqueConstraint(
            "IdEscenario", "Orden", name="UQ_PedidosEscenario_Orden"
        ),
        CheckConstraint("Orden > 0", name="CK_PedidosEscenario_Orden"),
    )

    IdEscenario: Mapped[str] = mapped_column(
        ForeignKey(
            "Escenarios.IdEscenario",
            name="FK_PedidosEscenario_Escenario",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )
    IdPedido: Mapped[str] = mapped_column(String(20), primary_key=True)
    Orden: Mapped[int] = mapped_column(
        Integer
    )  # position of the order in its scenario
    FechaPedido: Mapped[date] = mapped_column(Date)
    IdCliente: Mapped[str] = mapped_column(String(20))
    IdDestino: Mapped[str] = mapped_column(String(20))


class LineaPedidoEscenario(Base):
    """A line of an order of a generated or imported scenario."""

    __tablename__ = "LineasPedidoEscenario"
    __table_args__ = (
        ForeignKeyConstraint(
            ["IdEscenario", "IdPedido"],
            ["PedidosEscenario.IdEscenario", "PedidosEscenario.IdPedido"],
            name="FK_LineasPedidoEscenario_Pedido",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "NumeroLinea > 0", name="CK_LineasPedidoEscenario_Linea"
        ),
        CheckConstraint(
            "Cantidad > 0", name="CK_LineasPedidoEscenario_Cantidad"
        ),
    )

    IdEscenario: Mapped[str] = mapped_column(String(20), primary_key=True)
    IdPedido: Mapped[str] = mapped_column(String(20), primary_key=True)
    NumeroLinea: Mapped[int] = mapped_column(
        SmallInteger, primary_key=True, autoincrement=False
    )
    IdProducto: Mapped[str] = mapped_column(String(20))
    Cantidad: Mapped[int] = mapped_column(Integer)


class ProductoImportado(Base):
    """
    A product of POST /products/import (migration 0005). With the identifier of
    a class product it replaces that product in the catalog of the API; the
    class table Productos is never changed.
    """

    __tablename__ = "ProductosImportados"
    __table_args__ = (
        CheckConstraint(
            "PrecioVenta >= 0", name="CK_ProductosImportados_Precio"
        ),
        CheckConstraint(
            "TiempoFabricacionMedioDias >= 0",
            name="CK_ProductosImportados_Fabricacion",
        ),
        CheckConstraint(
            "CaducidadDias > 0", name="CK_ProductosImportados_Caducidad"
        ),
    )

    IdProducto: Mapped[str] = mapped_column(String(20), primary_key=True)
    Nombre: Mapped[str] = mapped_column(Unicode(150))
    PrecioVenta: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    TiempoFabricacionMedioDias: Mapped[int] = mapped_column(Integer)
    CaducidadDias: Mapped[int] = mapped_column(Integer)
    FechaImportacion: Mapped[datetime] = mapped_column(
        SECONDS, server_default=MATARO_NOW
    )


class DestinoImportado(Base):
    """
    A destination of POST /destinations/import (migration 0005), with its
    coordinates. The depot D000 is never imported; with the identifier of a
    class destination it replaces it in the catalog of the API.
    """

    __tablename__ = "DestinosImportados"
    __table_args__ = (
        CheckConstraint(
            "IdDestino <> 'D000'", name="CK_DestinosImportados_Deposito"
        ),
        CheckConstraint(
            "Latitud BETWEEN -90 AND 90 AND Longitud BETWEEN -180 AND 180",
            name="CK_DestinosImportados_Coordenadas",
        ),
        CheckConstraint(
            "KmDesdeMataro IS NULL OR KmDesdeMataro >= 0",
            name="CK_DestinosImportados_Km",
        ),
    )

    IdDestino: Mapped[str] = mapped_column(String(20), primary_key=True)
    Nombre: Mapped[str] = mapped_column(Unicode(200))
    Latitud: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    Longitud: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    KmDesdeMataro: Mapped[Decimal | None] = mapped_column(Numeric(10, 1))
    FechaImportacion: Mapped[datetime] = mapped_column(
        SECONDS, server_default=MATARO_NOW
    )


class Ejecucion(Base):
    """
    One optimization run (POST /optimize, migration 0003): status and progress
    while it runs, then the indicators of section 7.1. Deleting it deletes its
    routes, stops and infeasible orders.
    """

    __tablename__ = "Ejecuciones"
    __table_args__ = (
        CheckConstraint(
            "Algoritmo IN ('clarke_wright', 'ortools', 'metaheuristic')",
            name="CK_Ejecuciones_Algoritmo",
        ),
        CheckConstraint("LimiteTiempoS > 0", name="CK_Ejecuciones_Limite"),
        CheckConstraint(
            "Estado IN ('queued', 'running', 'done', 'failed')",
            name="CK_Ejecuciones_Estado",
        ),
        CheckConstraint(
            "Progreso BETWEEN 0 AND 1", name="CK_Ejecuciones_Progreso"
        ),
        CheckConstraint(
            "Mensaje IS NULL OR Mensaje IN ('fallback_reference',"
            " 'approximate_distances')",
            name="CK_Ejecuciones_Mensaje",
        ),
        # The runs of a scenario: the cascade when it is deleted, and the check
        # for runs in progress (migration 0009).
        Index("IX_Ejecuciones_Escenario", "IdEscenario", "Estado"),
    )

    IdEjecucion: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    IdEscenario: Mapped[str] = mapped_column(
        ForeignKey(
            "Escenarios.IdEscenario",
            name="FK_Ejecuciones_Escenario",
            ondelete="CASCADE",
        )
    )
    IdFlota: Mapped[int] = mapped_column(
        ForeignKey("ConfiguracionesFlota.IdFlota", name="FK_Ejecuciones_Flota")
    )
    Algoritmo: Mapped[str] = mapped_column(String(20))
    LimiteTiempoS: Mapped[int] = mapped_column(Integer)
    Estado: Mapped[str] = mapped_column(String(10), server_default="queued")
    Progreso: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), server_default="0"
    )
    Mensaje: Mapped[str | None] = mapped_column(String(30))
    OrigenDistancias: Mapped[str | None] = mapped_column(UnicodeText)
    NumCamiones: Mapped[int | None] = mapped_column(Integer)
    KmTotales: Mapped[Decimal | None] = mapped_column(Numeric(12, 1))
    CosteTotal: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    HorasTotales: Mapped[Decimal | None] = mapped_column(Numeric(12, 1))
    FactorCargaMedio: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    MargenCaducidadMedioH: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 1)
    )
    PedidosServidos: Mapped[int | None] = mapped_column(Integer)
    NumPedidosInviables: Mapped[int | None] = mapped_column(Integer)
    CotaInferiorCamiones: Mapped[int | None] = mapped_column(Integer)
    TiempoCalculoS: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    # Fuel and money (migration 0007); empty for runs made before it.
    # CosteTotal is the diesel cost.
    ConsumoLitros100Km: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    PrecioGasoleo: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 3)
    )  # EUR/L in Mataró when the run was made
    OrigenPrecio: Mapped[str | None] = mapped_column(
        String(10)
    )  # live, stale or reference
    LitrosCombustible: Mapped[Decimal | None] = mapped_column(Numeric(12, 1))
    Ingresos: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2)
    )  # sales of the orders served
    IngresosPerdidos: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2)
    )  # sales of the infeasible orders
    Beneficio: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2)
    )  # Ingresos - CosteTotal
    ErroresValidacion: Mapped[str | None] = mapped_column(
        UnicodeText
    )  # JSON list of the validator's messages
    Error: Mapped[str | None] = mapped_column(Unicode(400))
    FechaCreacion: Mapped[datetime] = mapped_column(
        SECONDS, server_default=MATARO_NOW
    )

    flota: Mapped[ConfiguracionFlota] = relationship()
    rutas: Mapped[list[Ruta]] = relationship(
        back_populates="ejecucion",
        order_by="Ruta.NumeroCamion",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    inviables: Mapped[list[PedidoInviable]] = relationship(
        order_by="PedidoInviable.IdPedido",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Ruta(Base):
    """The route of one truck in a run."""

    __tablename__ = "Rutas"
    __table_args__ = (
        UniqueConstraint(
            "IdEjecucion", "NumeroCamion", name="UQ_Rutas_Camion"
        ),
        CheckConstraint("NumeroCamion > 0", name="CK_Rutas_Camion"),
        CheckConstraint(
            "FactorCarga BETWEEN 0 AND 1", name="CK_Rutas_FactorCarga"
        ),
        CheckConstraint("Regreso >= Salida", name="CK_Rutas_Regreso"),
    )

    IdRuta: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    IdEjecucion: Mapped[int] = mapped_column(
        ForeignKey(
            "Ejecuciones.IdEjecucion",
            name="FK_Rutas_Ejecucion",
            ondelete="CASCADE",
        )
    )
    NumeroCamion: Mapped[int] = mapped_column(SmallInteger)
    Km: Mapped[Decimal] = mapped_column(Numeric(10, 1))
    DuracionH: Mapped[Decimal] = mapped_column(Numeric(10, 1))
    Unidades: Mapped[int] = mapped_column(Integer)
    FactorCarga: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    Salida: Mapped[datetime] = mapped_column(SECONDS)
    Regreso: Mapped[datetime] = mapped_column(SECONDS)
    LitrosCombustible: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 1)
    )  # migration 0007
    CosteCombustible: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    Ingresos: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    ejecucion: Mapped[Ejecucion] = relationship(back_populates="rutas")
    paradas: Mapped[list[Parada]] = relationship(
        order_by="Parada.Orden",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Parada(Base):
    """
    One stop of a route: the order delivered, in visiting order, with its
    arrival and expiry margin.
    """

    __tablename__ = "Paradas"
    __table_args__ = (CheckConstraint("Orden > 0", name="CK_Paradas_Orden"),)

    IdRuta: Mapped[int] = mapped_column(
        ForeignKey("Rutas.IdRuta", name="FK_Paradas_Ruta", ondelete="CASCADE"),
        primary_key=True,
    )
    Orden: Mapped[int] = mapped_column(
        SmallInteger, primary_key=True, autoincrement=False
    )
    IdPedido: Mapped[str] = mapped_column(
        String(20)
    )  # order identifier of the API ("25", "ORD0001")
    IdDestino: Mapped[str] = mapped_column(
        String(20)
    )  # class or imported destination (API identifier)
    LlegadaEstimada: Mapped[datetime] = mapped_column(SECONDS)
    MargenCaducidadH: Mapped[Decimal] = mapped_column(Numeric(10, 1))


class PedidoInviable(Base):
    """
    An order of the run's scenario that no truck can serve: it does not fit
    (ERR-04) or would expire (ERR-05).
    """

    __tablename__ = "PedidosInviables"
    __table_args__ = (
        CheckConstraint(
            "Motivo IN ('does_not_fit', 'would_expire')",
            name="CK_PedidosInviables_Motivo",
        ),
    )

    IdEjecucion: Mapped[int] = mapped_column(
        ForeignKey(
            "Ejecuciones.IdEjecucion",
            name="FK_PedidosInviables_Ejecucion",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )
    IdPedido: Mapped[str] = mapped_column(
        String(20), primary_key=True
    )  # order identifier of the API
    Motivo: Mapped[str] = mapped_column(String(20))
    Unidades: Mapped[int] = mapped_column(Integer)


CLASS_TABLES = [
    model.__tablename__
    for model in (Cliente, Provincia, Destino, Producto, Pedido, LineaPedido)
]


class PrecioCombustible(Base):
    """
    The fuel prices of Mataró read from the ministry's service (migration
    0007): the average, minimum and maximum of each fuel over the
    municipality's stations, as JSON. A new row is saved only when the prices
    change (migration 0009): FechaFuente is the ministry's time of the first
    reading with these prices, and FechaLectura the last time the API read them
    unchanged.
    """

    __tablename__ = "PreciosCombustible"

    IdLectura: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    Municipio: Mapped[str] = mapped_column(Unicode(100))
    FechaFuente: Mapped[datetime | None] = mapped_column(
        SECONDS
    )  # ministry's time of the first such reading
    FechaLectura: Mapped[datetime] = mapped_column(
        SECONDS
    )  # last time the API read these prices
    NumEstaciones: Mapped[int] = mapped_column(Integer)
    Precios: Mapped[str] = mapped_column(UnicodeText)


APP_TABLES = [
    model.__tablename__
    for model in (
        ProductoImportado,
        DestinoImportado,
        PrecioCombustible,
        ConfiguracionFlota,
        Escenario,
        PedidoEscenario,
        LineaPedidoEscenario,
        Ejecucion,
        Ruta,
        Parada,
        PedidoInviable,
    )
]
