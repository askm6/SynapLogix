"""Catalog reads of the API contract over the class database BDIADelivery.

GET /products, /destinations, /scenarios, /orders?scenario_id= and /orders/lines?scenario_id=.

Mapping of the class tables (docs/data/schema-mapping.md):
- Identifiers are the class integers as text ("25").
- Destinations are named "<Direccion>, <Ciudad> (<Provincia>)". The class database has no depot, so the
  fixed depot of the project, Mataró (D000), is added to /destinations, as the contract requires.
- The class database has no scenarios: its orders form one "real" scenario, BDIADelivery, created at the
  date of its first order. Scenarios created by the application will come with their own tables.
- Orders keep their date and time in the database; the contract carries the date only (order_date),
  while the time boundaries are pending (DEC-04).
- Order lines carry line_number, because the same product may appear on several lines of an order.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import Destination, ErrorDetail, Order, OrderLine, Product, ScenarioSummary
from app.db.models import Destino, LineaPedido, Pedido, Producto, Provincia
from app.db.session import get_session

router = APIRouter(tags=["catalog"])
SessionDep = Annotated[Session, Depends(get_session)]

# The depot of IA DELIVERY SL, start and end of every route (not part of the class database).
DEPOT = Destination(destination_id="D000", name="Mataró (depósito)", latitude=41.5381, longitude=2.4447)

CLASS_SCENARIO_ID = "BDIA"
CLASS_SCENARIO_NAME = "BDIADelivery"

NOT_FOUND = {404: {"model": dict[str, ErrorDetail], "description": "Unknown scenario"}}


@router.get("/products", response_model=list[Product])
def list_products(session: SessionDep) -> list[Product]:
    rows = session.execute(select(Producto).order_by(Producto.IdProducto)).scalars()
    return [
        Product(
            product_id=str(p.IdProducto),
            name=p.Nombre,
            sale_price=float(p.PrecioVenta),
            manufacturing_days=p.TiempoFabricacionMedioDias,
            shelf_life_days=p.CaducidadDias,
        )
        for p in rows
    ]


@router.get("/destinations", response_model=list[Destination])
def list_destinations(session: SessionDep) -> list[Destination]:
    rows = session.execute(
        select(Destino.IdDestino, Destino.Direccion, Destino.Ciudad, Provincia.Nombre, Destino.Latitud, Destino.Longitud)
        .outerjoin(Provincia, Provincia.IdProvincia == Destino.IdProvincia)
        .order_by(Destino.IdDestino)
    ).all()
    return [DEPOT] + [
        Destination(
            destination_id=str(id_),
            name=f"{street}, {city} ({province})" if province else f"{street}, {city}",
            latitude=float(lat) if lat is not None else None,
            longitude=float(lon) if lon is not None else None,
        )
        for id_, street, city, province, lat, lon in rows
    ]


def _require_scenario(scenario_id: str) -> None:
    if scenario_id != CLASS_SCENARIO_ID:
        raise HTTPException(
            status_code=404, detail={"message": f"Unknown scenario {scenario_id}", "field": "scenario_id"}
        )


@router.get("/scenarios", response_model=list[ScenarioSummary])
def list_scenarios(session: SessionDep) -> list[ScenarioSummary]:
    n_orders, first_order = session.execute(select(func.count(), func.min(Pedido.FechaPedido)).select_from(Pedido)).one()
    n_lines, units = session.execute(
        select(func.count(), func.coalesce(func.sum(func.cast(LineaPedido.Cantidad, Pedido.IdPedido.type)), 0)).select_from(
            LineaPedido
        )
    ).one()
    if not n_orders:
        return []
    return [
        ScenarioSummary(
            scenario_id=CLASS_SCENARIO_ID,
            name=CLASS_SCENARIO_NAME,
            type="real",
            seed=None,
            created_at=first_order.isoformat(timespec="seconds"),
            n_orders=n_orders,
            n_lines=n_lines,
            total_units=int(units),
        )
    ]


@router.get("/orders", response_model=list[Order], responses=NOT_FOUND)
def list_orders(session: SessionDep, scenario_id: Annotated[str, Query()]) -> list[Order]:
    _require_scenario(scenario_id)
    rows = session.execute(select(Pedido).order_by(Pedido.IdPedido)).scalars()
    return [
        Order(
            order_id=str(p.IdPedido),
            scenario_id=scenario_id,
            order_date=p.FechaPedido.date(),
            customer_id=str(p.IdCliente),
            destination_id=str(p.IdDestino),
        )
        for p in rows
    ]


@router.get("/orders/lines", response_model=list[OrderLine], responses=NOT_FOUND)
def list_order_lines(session: SessionDep, scenario_id: Annotated[str, Query()]) -> list[OrderLine]:
    _require_scenario(scenario_id)
    rows = session.execute(
        select(LineaPedido.IdPedido, LineaPedido.NumeroLinea, LineaPedido.IdProducto, LineaPedido.Cantidad).order_by(
            LineaPedido.IdPedido, LineaPedido.NumeroLinea
        )
    ).all()
    return [
        OrderLine(order_id=str(order), line_number=line, product_id=str(product), quantity=quantity)
        for order, line, product, quantity in rows
    ]
