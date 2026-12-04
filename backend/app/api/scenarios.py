"""Scenarios and their orders: GET /scenarios, POST /scenarios/generate, POST /orders/import,
DELETE /scenarios/{scenario_id}, GET /orders?scenario_id= and GET /orders/lines?scenario_id=.

Every scenario is a row of Escenarios. The class orders are the fixed real scenario BDIA ("BDIADelivery",
created at the date of its first order), read from the class tables; it cannot be deleted (409). Generated
scenarios (RF-05) are training scenarios GEN0001, GEN0002, ... with their own orders, built by the core
generator over the catalog (class plus imported rows, app/db/scenarios.py). Imported scenarios (RF-03) are
IMP0001, IMP0002, ... with the orders and lines of the files, checked row by row (app/api/validation.py): an
import with any invalid row creates nothing. Deleting a generated or imported scenario deletes its orders and
its runs.

Orders carry the date only (order_date): the class orders keep their time in the database while the time
boundaries are pending (DEC-04). Order lines carry line_number, because a product may repeat in an order.
"""
from __future__ import annotations

import json
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import validation
from app.api.catalog import DEPOT, catalog_destination_ids, catalog_product_ids
from app.api.schemas import ErrorDetail, OrderLine, OrdersImportResult, OrderSummary, RowError, ScenarioSummary, ScenarioType
from app.db import scenarios as data
from app.db.models import Ejecucion, Escenario
from app.db.session import SessionDep

router = APIRouter(tags=["scenarios"])
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": dict[str, ErrorDetail], "description": "Unknown scenario"}}


class GenerateScenarioRequest(BaseModel):
    """Body of POST /scenarios/generate, with the limits of the generator form."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    n_orders: int = Field(ge=1, le=5000)
    mean_lines: int = Field(ge=1, le=500)
    max_units: int = Field(ge=1, le=10_000)
    seed: int = Field(ge=0, le=2_147_483_647)


class ImportedScenario(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    type: Literal["training", "real"]


class OrdersImportRequest(BaseModel):
    """Body of POST /orders/import: the rows of the orders file and of the lines file, in file order."""

    model_config = ConfigDict(extra="forbid")

    scenario: ImportedScenario
    orders: list[dict[str, Any]]
    order_lines: list[dict[str, Any]]


def require(session: Session, scenario_id: str) -> Escenario:
    scenario = data.get(session, scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail={"message": f"Unknown scenario {scenario_id}", "field": "scenario_id"})
    return scenario


def summary(scenario: Escenario, totals: data.Totals) -> ScenarioSummary:
    return ScenarioSummary(
        scenario_id=scenario.IdEscenario,
        name=scenario.Nombre,
        type=cast(ScenarioType, scenario.Tipo),
        seed=scenario.Semilla,
        created_at=scenario.FechaCreacion.isoformat(timespec="seconds"),
        n_orders=totals.n_orders,
        n_lines=totals.n_lines,
        total_units=totals.total_units,
    )


@router.get("/scenarios", response_model=list[ScenarioSummary])
def list_scenarios(session: SessionDep) -> list[ScenarioSummary]:
    """Every scenario with its counts, newest first (the class scenario, the oldest, last)."""
    rows = session.execute(
        select(Escenario).order_by(Escenario.FechaCreacion.desc(), Escenario.IdEscenario.desc())
    ).scalars().all()
    class_totals = data.class_totals(session) if any(s.Origen == "class" for s in rows) else data.Totals(0, 0, 0)
    return [summary(s, data.totals(s, class_totals)) for s in rows]


@router.post("/scenarios/generate", response_model=ScenarioSummary, status_code=201)
def generate_scenario(request: GenerateScenarioRequest, session: SessionDep) -> ScenarioSummary:
    """Creates a reproducible training scenario (RF-05): the same parameters and seed give the same orders."""
    scenario = data.generate(
        session, request.name, request.n_orders, request.mean_lines, request.max_units, request.seed,
        catalog_product_ids(session), catalog_destination_ids(session),
    )
    session.commit()
    return summary(scenario, data.totals(scenario, data.Totals(0, 0, 0)))


@router.post("/orders/import", response_model=OrdersImportResult, response_model_exclude_unset=True)
def import_orders(request: OrdersImportRequest, session: SessionDep) -> OrdersImportResult:
    """Creates a scenario with the imported orders and lines (RF-03). Orders must go to known destinations
    (not the depot) and lines must name an order of the file and a known product; every order needs a line."""
    destination_ids = set(catalog_destination_ids(session)) - {DEPOT.destination_id}
    orders = validation.orders(request.orders, destination_ids)
    order_ids = {str(o.get("order_id", "")).strip() for o in request.orders if isinstance(o, dict)}
    lines = validation.order_lines(request.order_lines, order_ids, set(catalog_product_ids(session)))
    errors = orders.errors + lines.errors
    with_lines = {line["order_id"] for line in lines.valid}
    errors += [{"row": o["_row"], "field": "order_id", "code": "empty", "value": o["order_id"]}
               for o in orders.valid if not errors and o["order_id"] not in with_lines]
    if errors:
        return OrdersImportResult(dataset="orders", imported=0, scenario=None,
                                  errors=[RowError.model_validate(error) for error in errors])
    # The file's line numbers when it has them; otherwise each order's lines are numbered in file order.
    number: dict[str, int] = {}
    line_rows = []
    for line in lines.valid:
        number[line["order_id"]] = number.get(line["order_id"], 0) + 1
        line_rows.append(data.LineRow(line["order_id"], line.get("line_number") or number[line["order_id"]],
                                      line["product_id"], line["quantity"]))
    scenario = data.create_imported(
        session, request.scenario.name, request.scenario.type,
        [data.OrderRow(o["order_id"], o["order_date"], o["customer_id"], o["destination_id"]) for o in orders.valid],
        line_rows,
    )
    session.commit()
    return OrdersImportResult(dataset="orders", imported=len(orders.valid), errors=[],
                              scenario=summary(scenario, data.totals(scenario, data.Totals(0, 0, 0))))


@router.delete("/scenarios/{scenario_id}", status_code=204, responses=NOT_FOUND)
def delete_scenario(scenario_id: str, session: SessionDep) -> Response:
    """Deletes a generated or imported scenario with its orders and its runs."""
    scenario = require(session, scenario_id)
    if scenario.Origen == "class":
        raise HTTPException(status_code=409, detail={
            "message": f"{scenario_id} is the class database and cannot be deleted", "field": "scenario_id"})
    busy = session.scalar(select(Ejecucion.IdEjecucion).where(
        Ejecucion.IdEscenario == scenario_id, Ejecucion.Estado.in_(("queued", "running"))).limit(1))
    if busy is not None:
        raise HTTPException(status_code=409, detail={
            "message": f"{scenario_id} has a run in progress", "field": "scenario_id"})
    session.delete(scenario)
    session.commit()
    return Response(status_code=204)


def _json(rows: list[dict[str, object]]) -> Response:
    """A list of plain rows as JSON. Orders and lines come from the database with known types, so they are
    serialized directly instead of through one Pydantic object each: a 500,000-line scenario answers in about
    a second instead of eight. The response models above still document the shape."""
    return Response(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), media_type="application/json")


@router.get("/orders", response_model=list[OrderSummary], responses=NOT_FOUND)
def list_orders(session: SessionDep, scenario_id: Annotated[str, Query()]) -> Response:
    """The orders of a scenario, in its order, each with its number of lines and units."""
    scenario = require(session, scenario_id)
    totals = data.order_totals(session, scenario)
    return _json([
        {"order_id": o.order_id, "scenario_id": scenario_id, "order_date": o.order_date.isoformat(),
         "customer_id": o.customer_id, "destination_id": o.destination_id,
         "n_lines": totals.get(o.order_id, (0, 0))[0], "units": totals.get(o.order_id, (0, 0))[1]}
        for o in data.orders(session, scenario)
    ])


@router.get("/orders/lines", response_model=list[OrderLine], responses=NOT_FOUND)
def list_order_lines(session: SessionDep, scenario_id: Annotated[str, Query()]) -> Response:
    scenario = require(session, scenario_id)
    return _json([
        {"order_id": line.order_id, "line_number": line.line_number, "product_id": line.product_id,
         "quantity": line.quantity}
        for line in data.lines(session, scenario)
    ])
