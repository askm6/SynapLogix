"""Scenarios and their orders: GET /scenarios, POST /scenarios/generate, DELETE /scenarios/{scenario_id},
GET /orders?scenario_id= and GET /orders/lines?scenario_id=.

Every scenario is a row of Escenarios. The class orders are the fixed real scenario BDIA ("BDIADelivery",
created at the date of its first order), read from the class tables; it cannot be deleted (409). Generated
scenarios (RF-05) are training scenarios GEN0001, GEN0002, ... with their own orders, built by the core
generator over the class catalog (app/db/scenarios.py). Deleting one deletes its orders and its runs.

Orders carry the date only (order_date): the class orders keep their time in the database while the time
boundaries are pending (DEC-04). Order lines carry line_number, because a product may repeat in an order.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import ErrorDetail, Order, OrderLine, ScenarioSummary
from app.db import scenarios as data
from app.db.models import Ejecucion, Escenario
from app.db.session import get_session

router = APIRouter(tags=["scenarios"])
SessionDep = Annotated[Session, Depends(get_session)]
NOT_FOUND = {404: {"model": dict[str, ErrorDetail], "description": "Unknown scenario"}}


class GenerateScenarioRequest(BaseModel):
    """Body of POST /scenarios/generate, with the limits of the generator form."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    n_orders: int = Field(ge=1, le=5000)
    mean_lines: int = Field(ge=1, le=500)
    max_units: int = Field(ge=1, le=10_000)
    seed: int = Field(ge=0, le=2_147_483_647)


def require(session: Session, scenario_id: str) -> Escenario:
    scenario = data.get(session, scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail={"message": f"Unknown scenario {scenario_id}", "field": "scenario_id"})
    return scenario


def summary(scenario: Escenario, totals: data.Totals | None) -> ScenarioSummary:
    totals = totals or data.Totals(0, 0, 0)
    return ScenarioSummary(
        scenario_id=scenario.IdEscenario,
        name=scenario.Nombre,
        type=scenario.Tipo,
        seed=scenario.Semilla,
        created_at=scenario.FechaCreacion.isoformat(timespec="seconds"),
        n_orders=totals.n_orders,
        n_lines=totals.n_lines,
        total_units=totals.total_units,
    )


@router.get("/scenarios", response_model=list[ScenarioSummary])
def list_scenarios(session: SessionDep) -> list[ScenarioSummary]:
    """Every scenario with its counts, newest first (the class scenario, the oldest, last)."""
    totals = data.totals(session)
    rows = session.execute(
        select(Escenario).order_by(Escenario.FechaCreacion.desc(), Escenario.IdEscenario.desc())
    ).scalars()
    return [summary(s, totals.get(s.IdEscenario)) for s in rows]


@router.post("/scenarios/generate", response_model=ScenarioSummary, status_code=201)
def generate_scenario(request: GenerateScenarioRequest, session: SessionDep) -> ScenarioSummary:
    """Creates a reproducible training scenario (RF-05): the same parameters and seed give the same orders."""
    scenario = data.generate(session, request.name, request.n_orders, request.mean_lines, request.max_units,
                             request.seed)
    session.commit()
    return summary(scenario, data.totals(session).get(scenario.IdEscenario))


@router.delete("/scenarios/{scenario_id}", status_code=204, responses=NOT_FOUND)
def delete_scenario(scenario_id: str, session: SessionDep) -> Response:
    """Deletes a generated scenario with its orders and its runs."""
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


@router.get("/orders", response_model=list[Order], responses=NOT_FOUND)
def list_orders(session: SessionDep, scenario_id: Annotated[str, Query()]) -> list[Order]:
    scenario = require(session, scenario_id)
    return [
        Order(order_id=o.order_id, scenario_id=scenario_id, order_date=o.order_date, customer_id=o.customer_id,
              destination_id=o.destination_id)
        for o in data.orders(session, scenario)
    ]


@router.get("/orders/lines", response_model=list[OrderLine], responses=NOT_FOUND)
def list_order_lines(session: SessionDep, scenario_id: Annotated[str, Query()]) -> list[OrderLine]:
    scenario = require(session, scenario_id)
    return [
        OrderLine(order_id=l.order_id, line_number=l.line_number, product_id=l.product_id, quantity=l.quantity)
        for l in data.lines(session, scenario)
    ]
