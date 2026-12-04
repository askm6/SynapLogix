"""The catalog of the API contract: GET /products and /destinations, POST /products/import and
/destinations/import. Scenarios and their orders are in app/api/scenarios.py.

The catalog is the class catalog of BDIADelivery plus the imported rows (migration 0005):
- Class identifiers are the class integers as text ("25"); imported rows keep their own ("P001", "D001").
- An import adds new rows and updates existing ones, by identifier, and never deletes (as the contract asks).
  An imported row with the identifier of a class row replaces it in the catalog; the class tables
  Productos and Destinos are never changed.
- Class destinations are named "<Direccion>, <Ciudad> (<Provincia>)". The class database has no depot, so the
  fixed depot of the project, Mataró (D000), is added first; it is never replaced by an import.
- An import with any invalid row imports nothing and returns the errors, with the rows and fields of the file
  (app/api/validation.py).
"""
from __future__ import annotations

import json
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Body
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api import validation
from app.api.schemas import Destination, ImportResult, Product
from app.core.clock import now_mataro
from app.db.models import Destino, DestinoImportado, Producto, ProductoImportado, Provincia
from app.db.session import SessionDep

router = APIRouter(tags=["catalog"])
RowsBody = Annotated[list[dict[str, Any]], Body(description="The file's rows, in file order")]

# The depot of IA DELIVERY SL, start and end of every route (not part of the class database).
DEPOT = Destination(destination_id="D000", name="Mataró (depósito)", latitude=41.5381, longitude=2.4447)


def _product(id_: str, name: str, price: Decimal, manufacturing: int, shelf_life: int) -> Product:
    # Rows of the database, whose constraints already hold the contract's rules: built without validating
    # again, three times faster for the 10,000 class products.
    return Product.model_construct(product_id=id_, name=name, sale_price=float(price),
                                   manufacturing_days=manufacturing, shelf_life_days=shelf_life)


PRODUCT_COLUMNS = ("Nombre", "PrecioVenta", "TiempoFabricacionMedioDias", "CaducidadDias")


def catalog_products(session: Session) -> list[Product]:
    """Class products (unless an imported row replaces them), then the imported ones."""
    imported = {
        id_: _product(id_, *rest)
        for id_, *rest in session.execute(
            select(ProductoImportado.IdProducto, *(getattr(ProductoImportado, c) for c in PRODUCT_COLUMNS))
            .order_by(ProductoImportado.IdProducto)
        )
    }
    result = []
    for number, *rest in session.execute(
        select(Producto.IdProducto, *(getattr(Producto, c) for c in PRODUCT_COLUMNS)).order_by(Producto.IdProducto)
    ):
        id_ = str(number)
        result.append(imported.pop(id_) if id_ in imported else _product(id_, *rest))
    return result + list(imported.values())


def catalog_product_ids(session: Session) -> list[str]:
    """The identifiers of catalog_products(), in the same order, without building the products."""
    class_ids = [str(i) for i in session.scalars(select(Producto.IdProducto).order_by(Producto.IdProducto))]
    known = set(class_ids)
    imported = session.scalars(select(ProductoImportado.IdProducto).order_by(ProductoImportado.IdProducto))
    return class_ids + [i for i in imported if i not in known]


def catalog_destination_ids(session: Session) -> list[str]:
    """The identifiers of catalog_destinations(), in the same order (the depot first)."""
    class_ids = [str(i) for i in session.scalars(select(Destino.IdDestino).order_by(Destino.IdDestino))]
    known = set(class_ids) | {DEPOT.destination_id}
    imported = session.scalars(select(DestinoImportado.IdDestino).order_by(DestinoImportado.IdDestino))
    return [DEPOT.destination_id] + class_ids + [i for i in imported if i not in known]


def catalog_destinations(session: Session) -> list[Destination]:
    """The depot, the class destinations (unless an imported row replaces them), then the imported ones."""
    imported = {
        d.IdDestino: Destination(destination_id=d.IdDestino, name=d.Nombre, latitude=float(d.Latitud),
                                 longitude=float(d.Longitud),
                                 km_from_mataro=float(d.KmDesdeMataro) if d.KmDesdeMataro is not None else None)
        for d in session.execute(select(DestinoImportado).order_by(DestinoImportado.IdDestino)).scalars()
    }
    rows = session.execute(
        select(Destino.IdDestino, Destino.Direccion, Destino.Ciudad, Provincia.Nombre, Destino.Latitud, Destino.Longitud)
        .outerjoin(Provincia, Provincia.IdProvincia == Destino.IdProvincia)
        .order_by(Destino.IdDestino)
    ).all()
    result = [DEPOT]
    for id_, street, city, province, lat, lon in rows:
        result.append(imported.pop(str(id_)) if str(id_) in imported else Destination(
            destination_id=str(id_),
            name=f"{street}, {city} ({province})" if province else f"{street}, {city}",
            latitude=float(lat) if lat is not None else None,
            longitude=float(lon) if lon is not None else None,
        ))
    return result + list(imported.values())


@router.get("/products", response_model=list[Product])
def list_products(session: SessionDep) -> list[Product]:
    return catalog_products(session)


@router.get("/destinations", response_model=list[Destination])
def list_destinations(session: SessionDep) -> list[Destination]:
    return catalog_destinations(session)


def _merge(session: Session, table: str, key: str, columns: list[str], rows: list[list[Any]]) -> None:
    """Inserts or updates the rows by key in one statement (the rows travel as one JSON document)."""
    types = {"IdProducto": "varchar(20)", "IdDestino": "varchar(20)", "Nombre": "nvarchar(200)",
             "PrecioVenta": "decimal(10,2)", "TiempoFabricacionMedioDias": "int", "CaducidadDias": "int",
             "Latitud": "decimal(10,7)", "Longitud": "decimal(10,7)", "KmDesdeMataro": "decimal(10,1)"}
    with_clause = ", ".join(f"{c} {types[c]} '$[{i}]'" for i, c in enumerate(columns))
    updates = ", ".join(f"t.{c} = s.{c}" for c in columns if c != key)
    session.execute(text(
        f"MERGE {table} AS t USING (SELECT * FROM OPENJSON(:rows) WITH ({with_clause})) AS s ON t.{key} = s.{key} "
        f"WHEN MATCHED THEN UPDATE SET {updates}, t.FechaImportacion = :now "
        f"WHEN NOT MATCHED THEN INSERT ({', '.join(columns)}, FechaImportacion) "
        f"VALUES ({', '.join('s.' + c for c in columns)}, :now);"
    ), {"rows": json.dumps(rows, ensure_ascii=False), "now": now_mataro()})


@router.post("/products/import", response_model=ImportResult, response_model_exclude_unset=True)
def import_products(rows: RowsBody, session: SessionDep) -> ImportResult:
    """Adds new products and updates existing ones by product_id (RF-01)."""
    checked = validation.products(rows)
    if checked.errors:
        return ImportResult(dataset="products", imported=0, errors=validation.row_errors(checked))
    if checked.valid:
        _merge(session, "ProductosImportados", "IdProducto",
               ["IdProducto", "Nombre", "PrecioVenta", "TiempoFabricacionMedioDias", "CaducidadDias"],
               [[p["product_id"], p["name"], p["sale_price"], p["manufacturing_days"], p["shelf_life_days"]]
                for p in checked.valid])
        session.commit()
    return ImportResult(dataset="products", imported=len(checked.valid), errors=[])


@router.post("/destinations/import", response_model=ImportResult, response_model_exclude_unset=True)
def import_destinations(rows: RowsBody, session: SessionDep) -> ImportResult:
    """Adds new destinations and updates existing ones by destination_id (RF-02). The depot D000 is fixed: a
    row with its identifier is left out."""
    checked = validation.destinations(rows)
    if checked.errors:
        return ImportResult(dataset="destinations", imported=0, errors=validation.row_errors(checked))
    kept = [d for d in checked.valid if d["destination_id"] != DEPOT.destination_id]
    if kept:
        _merge(session, "DestinosImportados", "IdDestino",
               ["IdDestino", "Nombre", "Latitud", "Longitud", "KmDesdeMataro"],
               [[d["destination_id"], d["name"], d["latitude"], d["longitude"], d["km_from_mataro"]] for d in kept])
        session.commit()
    return ImportResult(dataset="destinations", imported=len(kept), errors=[])
