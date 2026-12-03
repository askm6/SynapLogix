"""Catalog reads of the API contract over the class database BDIADelivery: GET /products and /destinations.
Scenarios and their orders are in app/api/scenarios.py.

Mapping of the class tables (docs/data/schema-mapping.md):
- Identifiers are the class integers as text ("25").
- Destinations are named "<Direccion>, <Ciudad> (<Provincia>)". The class database has no depot, so the
  fixed depot of the project, Mataró (D000), is added to /destinations, as the contract requires.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import Destination, Product
from app.db.models import Destino, Producto, Provincia
from app.db.session import get_session

router = APIRouter(tags=["catalog"])
SessionDep = Annotated[Session, Depends(get_session)]

# The depot of IA DELIVERY SL, start and end of every route (not part of the class database).
DEPOT = Destination(destination_id="D000", name="Mataró (depósito)", latitude=41.5381, longitude=2.4447)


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
