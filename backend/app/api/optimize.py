"""Optimization and results (CU-05, CU-06): POST /optimize, GET /results, GET /results/{run_id},
DELETE /results/{run_id}.

POST /optimize answers at once with the run's identifier ("RUN" and four digits); the run executes in the
background (app/optim/runs.py) and the interface polls GET /results/{run_id} every second for its status and
progress. GET /results lists finished runs only, newest first. A run that is still queued or running cannot
be deleted (409).
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.catalog import CLASS_SCENARIO_ID, CLASS_SCENARIO_NAME
from app.api.fleet import fleet_id, parse_fleet_id
from app.api.schemas import (
    ErrorDetail,
    FleetSnapshot,
    InfeasibleOrder,
    OptimizeRequest,
    OptimizeResponse,
    Run,
    RunDetail,
    RunKpis,
    RouteDetail,
    Stop,
)
from app.db.models import ConfiguracionFlota, Ejecucion, Pedido, Ruta
from app.db.session import get_session
from app.optim import runs

router = APIRouter(tags=["optimization"])
SessionDep = Annotated[Session, Depends(get_session)]
SCENARIO_NAMES = {CLASS_SCENARIO_ID: CLASS_SCENARIO_NAME}
NOT_FOUND = {404: {"model": dict[str, ErrorDetail], "description": "Unknown scenario, fleet or run"}}


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _not_found(message: str, field: str | None) -> HTTPException:
    return HTTPException(status_code=404, detail={"message": message, "field": field})


def _run(row: Ejecucion) -> Run:
    done = row.Estado == "done"
    return Run(
        run_id=runs.run_id(row.IdEjecucion),
        scenario_id=row.IdEscenario,
        fleet_id=fleet_id(row.IdFlota),
        algorithm=row.Algoritmo,
        n_trucks=row.NumCamiones if done else 0,
        total_km=float(row.KmTotales) if done else 0.0,
        total_cost=float(row.CosteTotal) if done else 0.0,
        computation_time_s=float(row.TiempoCalculoS) if done else 0.0,
        created_at=_iso(row.FechaCreacion),
    )


def _find(session: Session, run_id: str) -> Ejecucion:
    id_ = runs.parse_run_id(run_id)
    row = session.get(Ejecucion, id_) if id_ is not None else None
    if row is None:
        raise _not_found(f"Unknown run {run_id}", "run_id")
    return row


@router.post("/optimize", response_model=OptimizeResponse, status_code=202, responses=NOT_FOUND)
def optimize(request: OptimizeRequest, session: SessionDep) -> OptimizeResponse:
    """Queues an optimization of a scenario with a saved fleet and returns its run_id at once."""
    if request.scenario_id not in SCENARIO_NAMES:
        raise _not_found(f"Unknown scenario {request.scenario_id}", "scenario_id")
    id_flota = parse_fleet_id(request.fleet_id)
    if id_flota is None or session.get(ConfiguracionFlota, id_flota) is None:
        raise _not_found(f"Unknown fleet {request.fleet_id}", "fleet_id")
    row = Ejecucion(IdEscenario=request.scenario_id, IdFlota=id_flota, Algoritmo=request.algorithm,
                    LimiteTiempoS=request.time_limit_s, Estado="queued")
    session.add(row)
    session.commit()
    runs.submit(row.IdEjecucion)
    return OptimizeResponse(run_id=runs.run_id(row.IdEjecucion), status="queued")


@router.get("/results", response_model=list[Run])
def list_results(session: SessionDep) -> list[Run]:
    """Finished runs, newest first."""
    rows = session.execute(
        select(Ejecucion).where(Ejecucion.Estado == "done").order_by(Ejecucion.IdEjecucion.desc())
    ).scalars()
    return [_run(row) for row in rows]


@router.get("/results/{run_id}", response_model=RunDetail, response_model_exclude_unset=True, responses=NOT_FOUND)
def get_result(run_id: str, session: SessionDep) -> RunDetail:
    """Status and progress of a run; when done, its indicators, routes, stops and infeasible orders."""
    row = _find(session, run_id)
    flota = row.flota
    detail = {
        "run": _run(row),
        "status": row.Estado,
        "progress": float(row.Progreso),
        "scenario_name": SCENARIO_NAMES.get(row.IdEscenario, row.IdEscenario),
        "fleet": FleetSnapshot(
            fleet_id=fleet_id(flota.IdFlota),
            capacity_units=flota.CapacidadUnidades,
            speed_kmh=float(flota.VelocidadKmh),
            cost_per_km=float(flota.CostePorKm),
            max_driving_hours=float(flota.HorasMaxConduccion) if flota.HorasMaxConduccion is not None else None,
        ),
        "kpis": None,
        "routes": [],
        "stops": [],
        "infeasible": [],
        "validation_errors": [],
    }
    if row.Mensaje:
        detail["message"] = row.Mensaje
    if row.Error:
        detail["error"] = row.Error
    if row.Estado == "done":
        name = runs.run_id(row.IdEjecucion)
        rutas = session.execute(
            select(Ruta).where(Ruta.IdEjecucion == row.IdEjecucion).options(selectinload(Ruta.paradas))
            .order_by(Ruta.NumeroCamion)
        ).scalars().all()
        destinations = dict(session.execute(
            select(Pedido.IdPedido, Pedido.IdDestino).where(Pedido.IdPedido.in_([i.IdPedido for i in row.inviables]))
        ).all()) if row.inviables else {}
        detail.update(
            kpis=RunKpis(
                total_hours=float(row.HorasTotales),
                avg_load_factor=float(row.FactorCargaMedio),
                avg_expiry_margin_h=float(row.MargenCaducidadMedioH),
                orders_served=row.PedidosServidos,
                orders_infeasible=row.NumPedidosInviables,
                lower_bound=row.CotaInferiorCamiones,
            ),
            routes=[
                RouteDetail(
                    route_id=runs.route_id(name, r.NumeroCamion), run_id=name, truck_number=r.NumeroCamion,
                    km=float(r.Km), duration_h=float(r.DuracionH), units=r.Unidades,
                    load_factor=float(r.FactorCarga), departure_at=_iso(r.Salida), return_at=_iso(r.Regreso),
                )
                for r in rutas
            ],
            stops=[
                Stop(
                    route_id=runs.route_id(name, r.NumeroCamion), stop_order=p.Orden,
                    destination_id=str(p.IdDestino), order_id=str(p.IdPedido),
                    estimated_arrival=_iso(p.LlegadaEstimada), expiry_margin_h=float(p.MargenCaducidadH),
                )
                for r in rutas
                for p in r.paradas
            ],
            infeasible=[
                InfeasibleOrder(order_id=str(i.IdPedido), destination_id=str(destinations[i.IdPedido]),
                                units=i.Unidades, reason=i.Motivo)
                for i in row.inviables
            ],
            validation_errors=json.loads(row.ErroresValidacion or "[]"),
        )
    return RunDetail(**detail)


@router.delete("/results/{run_id}", status_code=204, responses=NOT_FOUND)
def delete_result(run_id: str, session: SessionDep) -> Response:
    """Deletes a finished or failed run with its routes, stops and infeasible orders."""
    row = _find(session, run_id)
    if row.Estado in ("queued", "running"):
        raise HTTPException(status_code=409, detail={"message": f"Run {run_id} is still {row.Estado}", "field": "run_id"})
    session.delete(row)
    session.commit()
    return Response(status_code=204)
