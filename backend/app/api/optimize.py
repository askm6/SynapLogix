"""
Optimization and results (CU-05, CU-06): POST /optimize, GET /results, GET
/results/{run_id}, DELETE /results/{run_id}.

POST /optimize answers at once with the run's identifier ("RUN" and four
digits); the run executes in the background (app/optim/runs.py) and the
interface polls GET /results/{run_id} every second for its status and progress.
GET /results lists finished runs only, newest first. A run that is still queued
or running cannot be deleted (409).
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, cast

from fastapi import APIRouter, HTTPException, Response
from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.fleet import fleet_id, parse_fleet_id
from app.api.schemas import (
    Algorithm,
    ErrorDetail,
    FleetSnapshot,
    FuelPriceStatus,
    InfeasibleOrder,
    InfeasibleReason,
    OptimizeRequest,
    OptimizeResponse,
    RoadLeg,
    RoadRouteRequest,
    RouteDetail,
    Run,
    RunDetail,
    RunKpis,
    RunMessage,
    RunStatus,
    Stop,
)
from app.core.clock import now_mataro
from app.core.config import get_settings
from app.db import scenarios
from app.db.models import ConfiguracionFlota, Ejecucion, Escenario, Ruta
from app.db.session import SessionDep
from app.optim import runs
from app.optim.distances import DistanceSource
from app.optim.osrm_distances import request_osrm

router = APIRouter(tags=["optimization"])
_distance_source_adapter: TypeAdapter[DistanceSource] = TypeAdapter(
    DistanceSource
)
NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {
        "model": dict[str, ErrorDetail],
        "description": "Unknown scenario, fleet or run",
    }
}


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _number(value: Decimal | None) -> float:
    """
    A stored indicator as a number (only read for finished runs, where every
    indicator is filled).
    """
    return float(value) if value is not None else 0.0


def _optional(value: Decimal | None) -> float | None:
    """
    A figure that runs made before fuel costs (migration 0007) do not have.
    """
    return float(value) if value is not None else None


def _not_found(message: str, field: str | None) -> HTTPException:
    return HTTPException(
        status_code=404, detail={"message": message, "field": field}
    )


def _run(row: Ejecucion) -> Run:
    done = row.Estado == "done"
    return Run(
        run_id=runs.run_id(row.IdEjecucion),
        scenario_id=row.IdEscenario,
        fleet_id=fleet_id(row.IdFlota),
        algorithm=cast(Algorithm, row.Algoritmo),
        n_trucks=(row.NumCamiones or 0) if done else 0,
        total_km=_number(row.KmTotales) if done else 0.0,
        total_cost=_number(row.CosteTotal) if done else 0.0,
        computation_time_s=_number(row.TiempoCalculoS) if done else 0.0,
        created_at=_iso(row.FechaCreacion),
    )


def _find(session: Session, run_id: str) -> Ejecucion:
    id_ = runs.parse_run_id(run_id)
    row = session.get(Ejecucion, id_) if id_ is not None else None
    if row is None:
        raise _not_found(f"Unknown run {run_id}", "run_id")
    return row


def _check_active_runs(session: Session) -> None:
    """Refuse a new run while the configured number of runs is still pending."""
    limit = get_settings().max_active_runs
    if limit is None:
        return
    active = session.scalar(
        select(func.count())
        .select_from(Ejecucion)
        .where(Ejecucion.Estado.in_(("queued", "running")))
    )
    if (active or 0) >= limit:
        raise HTTPException(
            status_code=429,
            detail={
                "message": "Too many optimizations in progress, try again in a moment",
                "field": None,
            },
            headers={"Retry-After": "30"},
        )


@router.post(
    "/optimize",
    response_model=OptimizeResponse,
    status_code=202,
    responses={
        **NOT_FOUND,
        429: {
            "model": dict[str, ErrorDetail],
            "description": "Too many optimizations queued or running",
        },
    },
)
def optimize(
    request: OptimizeRequest, session: SessionDep
) -> OptimizeResponse:
    """
    Queues an optimization of a scenario with a saved fleet and returns its
    run_id at once.
    """
    if (
        request.distance_provider == "osrm"
        and not get_settings().osrm_host.strip()
    ):
        raise HTTPException(
            status_code=503,
            detail={
                "message": "OSRM is not configured", "field": "distance_provider",
            },
        )
    _check_active_runs(session)
    if scenarios.get(session, request.scenario_id) is None:
        raise _not_found(
            f"Unknown scenario {request.scenario_id}", "scenario_id"
        )
    id_flota = parse_fleet_id(request.fleet_id)
    if id_flota is None or session.get(ConfiguracionFlota, id_flota) is None:
        raise _not_found(f"Unknown fleet {request.fleet_id}", "fleet_id")
    # Its creation time, in Mataró, is also the moment it plans from: no truck
    # leaves before it.
    row = Ejecucion(
        IdEscenario=request.scenario_id,
        IdFlota=id_flota,
        Algoritmo=request.algorithm,
        LimiteTiempoS=request.time_limit_s,
        Estado="queued",
        FechaCreacion=now_mataro(),
    )
    session.add(row)
    session.commit()
    runs.submit(row.IdEjecucion, request.distance_provider)
    return OptimizeResponse(
        run_id=runs.run_id(row.IdEjecucion), status="queued"
    )


_road_legs_adapter: TypeAdapter[list[RoadLeg]] = TypeAdapter(list[RoadLeg])


@router.post("/map/osrm-route", response_model=list[RoadLeg])
def get_osrm_route(request: RoadRouteRequest) -> list[RoadLeg]:
    """Draw a sequence of stops using the configured OSRM car graph."""
    settings = get_settings()
    if not settings.osrm_host.strip():
        raise HTTPException(
            status_code=503,
            detail={"message": "OSRM is not configured", "field": None},
        )
    coordinates = ";".join(
        f"{lon:.7f},{lat:.7f}" for lat, lon in request.points
    )
    path = (
        f"/route/v1/driving/{coordinates}"
        "?overview=false&steps=true&geometries=polyline6"
        "&continue_straight=false"
    )
    try:
        payload = request_osrm(
            settings.osrm_host, settings.osrm_port, path,
            timeout=settings.osrm_timeout_s,
            max_response_bytes=4 * 1024 * 1024,
        )
        if not isinstance(payload, dict) or payload.get("code") != "Ok":
            raise ValueError("OSRM did not resolve the route")
        routes = payload.get("routes")
        if not isinstance(routes, list) or not routes:
            raise ValueError("OSRM returned no route")
        route = routes[0]
        if not isinstance(route, dict):
            raise ValueError("OSRM returned an invalid route")
        legs = _road_legs_adapter.validate_python(route.get("legs"))
        if len(legs) != len(request.points) - 1:
            raise ValueError("OSRM returned an unexpected number of legs")
    except ValueError as error:
        raise HTTPException(
            status_code=502,
            detail={"message": "Local OSRM route geometry is unavailable"},
        ) from error
    return legs


@router.get("/results", response_model=list[Run])
def list_results(session: SessionDep) -> list[Run]:
    """Finished runs, newest first."""
    rows = session.execute(
        select(Ejecucion)
        .where(Ejecucion.Estado == "done")
        .order_by(Ejecucion.IdEjecucion.desc())
    ).scalars()
    return [_run(row) for row in rows]


@router.get(
    "/results/{run_id}",
    response_model=RunDetail,
    response_model_exclude_unset=True,
    responses=NOT_FOUND,
)
def get_result(run_id: str, session: SessionDep) -> RunDetail:
    """
    Status and progress of a run; when done, its indicators, routes, stops and
    infeasible orders.
    """
    row = _find(session, run_id)
    flota = row.flota
    scenario = session.get(Escenario, row.IdEscenario)
    detail = RunDetail(
        run=_run(row),
        status=cast(RunStatus, row.Estado),
        progress=float(row.Progreso),
        scenario_name=(
            scenario.Nombre if scenario is not None else row.IdEscenario
        ),
        fleet=FleetSnapshot(
            fleet_id=fleet_id(flota.IdFlota),
            capacity_units=flota.CapacidadUnidades,
            speed_kmh=float(flota.VelocidadKmh),
            fuel_l_per_100km=float(flota.ConsumoLitros100Km),
            max_driving_hours=(
                float(flota.HorasMaxConduccion)
                if flota.HorasMaxConduccion is not None
                else None
            ),
        ),
        kpis=None,
        routes=[],
        stops=[],
        infeasible=[],
        validation_errors=[],
    )
    # Optional fields are sent only when they have a value (the contract's
    # message is optional, not nullable).
    if row.OrigenDistancias is not None:
        detail.distance_source = _distance_source_adapter.validate_json(
            row.OrigenDistancias
        )
    if row.Mensaje:
        detail.message = cast(RunMessage, row.Mensaje)
    if row.Error:
        detail.error = row.Error
    if row.Estado != "done":
        return detail

    name = runs.run_id(row.IdEjecucion)
    rutas = (
        session.execute(
            select(Ruta)
            .where(Ruta.IdEjecucion == row.IdEjecucion)
            .options(selectinload(Ruta.paradas))
            .order_by(Ruta.NumeroCamion)
        )
        .scalars()
        .all()
    )
    destinations = (
        scenarios.destinations_of(
            session, scenario, (i.IdPedido for i in row.inviables)
        )
        if row.inviables and scenario is not None
        else {}
    )
    detail.kpis = RunKpis(
        total_hours=_number(row.HorasTotales),
        avg_load_factor=_number(row.FactorCargaMedio),
        avg_expiry_margin_h=_number(row.MargenCaducidadMedioH),
        orders_served=row.PedidosServidos or 0,
        orders_infeasible=row.NumPedidosInviables or 0,
        lower_bound=row.CotaInferiorCamiones or 0,
        fuel_l_per_100km=_optional(row.ConsumoLitros100Km),
        fuel_litres=_optional(row.LitrosCombustible),
        fuel_price_eur_l=_optional(row.PrecioGasoleo),
        fuel_price_status=(
            cast(FuelPriceStatus, row.OrigenPrecio)
            if row.OrigenPrecio
            else None
        ),
        revenue=_optional(row.Ingresos),
        lost_revenue=_optional(row.IngresosPerdidos),
        profit=_optional(row.Beneficio),
    )
    detail.routes = [
        RouteDetail(
            route_id=runs.route_id(name, r.NumeroCamion),
            run_id=name,
            truck_number=r.NumeroCamion,
            km=float(r.Km),
            duration_h=float(r.DuracionH),
            units=r.Unidades,
            load_factor=float(r.FactorCarga),
            departure_at=_iso(r.Salida),
            return_at=_iso(r.Regreso),
            fuel_litres=_optional(r.LitrosCombustible),
            fuel_cost=_optional(r.CosteCombustible),
            revenue=_optional(r.Ingresos),
        )
        for r in rutas
    ]
    detail.stops = [
        Stop(
            route_id=runs.route_id(name, r.NumeroCamion),
            stop_order=p.Orden,
            destination_id=p.IdDestino,
            order_id=p.IdPedido,
            estimated_arrival=_iso(p.LlegadaEstimada),
            expiry_margin_h=float(p.MargenCaducidadH),
        )
        for r in rutas
        for p in r.paradas
    ]
    detail.infeasible = [
        InfeasibleOrder(
            order_id=i.IdPedido,
            destination_id=destinations.get(i.IdPedido, ""),
            units=i.Unidades,
            reason=cast(InfeasibleReason, i.Motivo),
        )
        for i in row.inviables
    ]
    detail.validation_errors = json.loads(row.ErroresValidacion or "[]")
    return detail


@router.delete("/results/{run_id}", status_code=204, responses=NOT_FOUND)
def delete_result(run_id: str, session: SessionDep) -> Response:
    """
    Deletes a finished or failed run with its routes, stops and infeasible
    orders.
    """
    row = _find(session, run_id)
    if row.Estado in ("queued", "running"):
        raise HTTPException(
            status_code=409,
            detail={
                "message": f"Run {run_id} is still {row.Estado}",
                "field": "run_id",
            },
        )
    session.delete(row)
    session.commit()
    return Response(status_code=204)
