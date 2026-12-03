"""Optimization runs (CU-05): load a scenario from SQL Server, solve it, store the result.

POST /optimize stores a run as "queued" and hands it to a single worker thread, so runs execute one at a time
in the order they were requested. The worker marks it "running", writes its progress (0 to 1) at most twice a
second, and finally stores routes, stops, infeasible orders and indicators ("done"), or the error ("failed").
The interface polls GET /results/{run_id} meanwhile.

The solving follows section 4.3 of the report, the same steps as the frontend's mock solver
(frontend/src/services/mocks/solver/solve.ts): infeasible orders (ERR-04, ERR-05), the Clarke-Wright
reference, then the simulated annealing or OR-Tools within the time limit, the independent validator and the
indicators. Distances are Haversine x 1.25 until OSRM is integrated (ERR-06, message approximate_distances).
"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.catalog import CLASS_SCENARIO_ID, DEPOT as DEPOT_DESTINATION
from app.db.models import (
    ConfiguracionFlota,
    Destino,
    Ejecucion,
    LineaPedido,
    Parada,
    Pedido,
    PedidoInviable,
    Producto,
    Ruta,
)
from app.db.session import get_engine
from app.optim.ortools_vrp import solve_ortools
from synaplogix.data import DEPOT
from synaplogix.models import Destination, Fleet, Order, OrderLine, Product
from synaplogix.routing import (
    DOES_NOT_FIT,
    Instance,
    clarke_wright,
    distance_matrix,
    simulated_annealing,
    truck_lower_bound,
    validate_solution,
)

log = logging.getLogger(__name__)

REASONS = {DOES_NOT_FIT: "does_not_fit"}  # anything else is "would_expire"
PROGRESS_EVERY_S = 0.5

_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="optimizer")


def run_id(id_: int) -> str:
    return f"RUN{id_:04d}"


def parse_run_id(value: str) -> int | None:
    """'RUN0001' -> 1; None for anything that is not a run identifier."""
    digits = value[3:]
    return int(digits) if value.startswith("RUN") and digits.isdigit() else None


def route_id(run: str, truck: int) -> str:
    return f"{run}-R{truck:03d}"


# ------------------------------------------------------------------------------------- the problem
@dataclass
class Problem:
    orders: list[Order]
    products: dict[str, Product]
    destinations: dict[str, Destination]
    fleet: Fleet


def load_problem(session: Session, scenario_id: str, fleet: ConfiguracionFlota) -> Problem:
    """Orders, lines, products and destinations of a scenario, as the core's data model."""
    if scenario_id != CLASS_SCENARIO_ID:
        raise ValueError(f"Unknown scenario {scenario_id}")
    lines: dict[int, list[OrderLine]] = defaultdict(list)
    product_ids: set[int] = set()
    for id_pedido, id_producto, cantidad in session.execute(
        select(LineaPedido.IdPedido, LineaPedido.IdProducto, LineaPedido.Cantidad).order_by(
            LineaPedido.IdPedido, LineaPedido.NumeroLinea
        )
    ):
        lines[id_pedido].append(OrderLine(product=str(id_producto), quantity=cantidad))
        product_ids.add(id_producto)
    orders = [
        Order(id=str(p.IdPedido), order_date=p.FechaPedido.date(), customer=str(p.IdCliente),
              destination=str(p.IdDestino), lines=lines[p.IdPedido])
        for p in session.execute(select(Pedido).order_by(Pedido.IdPedido)).scalars()
        if lines[p.IdPedido]
    ]
    products = {
        str(p.IdProducto): Product(str(p.IdProducto), p.Nombre, float(p.PrecioVenta), p.TiempoFabricacionMedioDias,
                                   p.CaducidadDias)
        for p in session.execute(select(Producto).where(Producto.IdProducto.in_(product_ids))).scalars()
    }
    destination_ids = {int(o.destination) for o in orders}
    destinations = {
        DEPOT: Destination(DEPOT, DEPOT_DESTINATION.name, DEPOT_DESTINATION.latitude, DEPOT_DESTINATION.longitude)
    }
    for id_, ciudad, lat, lon in session.execute(
        select(Destino.IdDestino, Destino.Ciudad, Destino.Latitud, Destino.Longitud).where(
            Destino.IdDestino.in_(destination_ids)
        )
    ):
        destinations[str(id_)] = Destination(str(id_), ciudad, float(lat), float(lon))
    return Problem(
        orders,
        products,
        destinations,
        Fleet(
            fleet.CapacidadUnidades,
            float(fleet.VelocidadKmh),
            float(fleet.CostePorKm),
            float(fleet.HorasMaxConduccion) if fleet.HorasMaxConduccion is not None else None,
        ),
    )


# ------------------------------------------------------------------------------------- the solution
@dataclass
class Solution:
    instance: Instance
    routes: list[list[str]]
    infeasible: dict[str, str]
    feasible: list[str]
    validation_errors: list[str]
    computation_time_s: float
    fallback: bool = False


def solve(problem: Problem, algorithm: str, seconds: float, seed: int = 1, on_progress=lambda fraction: None) -> Solution:
    """Section 4.3, steps 3 to 6. Progress: 2 % after the feasibility check, 5 to 100 % during the search."""
    started = time.perf_counter()
    inst = Instance.build(problem.orders, problem.products, distance_matrix(problem.destinations), problem.fleet)
    infeasible = inst.infeasible_orders()
    feasible = [o.id for o in problem.orders if o.id not in infeasible]
    on_progress(0.02)
    routes = clarke_wright(inst, feasible)
    fallback = False
    if algorithm == "metaheuristic":
        routes = simulated_annealing(inst, routes, seconds, seed, on_progress=lambda f: on_progress(0.05 + 0.95 * f))
    elif algorithm == "ortools":
        found = _with_clock(lambda: solve_ortools(inst, feasible, routes, seconds), seconds, on_progress)
        if found is None:
            fallback = True  # ERR-07: no solution within the limit, keep the Clarke-Wright reference
        else:
            routes = found
    on_progress(1.0)
    return Solution(inst, routes, infeasible, feasible, validate_solution(inst, routes, feasible),
                    time.perf_counter() - started, fallback)


def _with_clock(work, seconds: float, on_progress):
    """Runs `work` (OR-Tools, which reports no progress) while a timer reports the elapsed fraction."""
    done = threading.Event()

    def tick() -> None:
        start = time.perf_counter()
        while not done.wait(PROGRESS_EVERY_S):
            on_progress(0.05 + 0.95 * min(1.0, (time.perf_counter() - start) / seconds))

    clock = threading.Thread(target=tick, daemon=True)
    clock.start()
    try:
        return work()
    finally:
        done.set()
        clock.join()


def _second(moment: datetime) -> datetime:
    """Rounds to the second, as the API serializes date-times."""
    return (moment + timedelta(microseconds=500_000)).replace(microsecond=0)


def store(session: Session, run: Ejecucion, solution: Solution) -> None:
    """Writes routes, stops, infeasible orders and indicators of a finished run."""
    inst, fleet = solution.instance, solution.instance.fleet
    total_km = total_hours = load_sum = margin_sum = 0.0
    n_stops = 0
    for truck, route in enumerate(solution.routes, 1):
        _, km, arrivals = inst.evaluate(route)
        units = sum(inst.units[o] for o in route)
        duration = inst.with_rest_breaks(inst.hours(km))
        departure = max(inst.departure[o] for o in route)
        ruta = Ruta(
            NumeroCamion=truck, Km=Decimal(f"{km:.1f}"), DuracionH=Decimal(f"{duration:.1f}"), Unidades=units,
            FactorCarga=Decimal(f"{units / fleet.capacity_units:.3f}"), Salida=_second(departure),
            Regreso=_second(departure + timedelta(hours=duration)),
        )
        for k, (order, arrival) in enumerate(zip(route, arrivals), 1):
            margin = (inst.deadline[order] - arrival).total_seconds() / 3600
            ruta.paradas.append(Parada(
                Orden=k, IdPedido=int(order), IdDestino=int(inst.destination[order]),
                LlegadaEstimada=_second(arrival), MargenCaducidadH=Decimal(f"{margin:.1f}"),
            ))
            margin_sum += margin
            n_stops += 1
        run.rutas.append(ruta)
        total_km += km
        total_hours += duration
        load_sum += units / fleet.capacity_units
    for order, reason in solution.infeasible.items():
        run.inviables.append(PedidoInviable(IdPedido=int(order), Motivo=REASONS.get(reason, "would_expire"),
                                            Unidades=inst.units[order]))
    n = len(solution.routes)
    run.NumCamiones = n
    run.KmTotales = Decimal(f"{total_km:.1f}")
    run.CosteTotal = Decimal(f"{total_km * fleet.cost_per_km:.2f}")
    run.HorasTotales = Decimal(f"{total_hours:.1f}")
    run.FactorCargaMedio = Decimal(f"{load_sum / n:.3f}") if n else Decimal(0)
    run.MargenCaducidadMedioH = Decimal(f"{margin_sum / n_stops:.1f}") if n_stops else Decimal(0)
    run.PedidosServidos = n_stops
    run.NumPedidosInviables = len(solution.infeasible)
    run.CotaInferiorCamiones = truck_lower_bound(inst, solution.feasible)
    run.TiempoCalculoS = Decimal(f"{solution.computation_time_s:.3f}")
    run.ErroresValidacion = json.dumps(solution.validation_errors, ensure_ascii=False)
    run.Mensaje = "fallback_reference" if solution.fallback else "approximate_distances"
    run.Progreso = Decimal(1)
    run.Estado = "done"


# ------------------------------------------------------------------------------------- execution
def submit(id_: int) -> None:
    """Queues a stored run for the worker thread."""
    _worker.submit(execute, id_)


def execute(id_: int) -> None:
    engine = get_engine()
    with Session(engine) as session:
        run = session.get(Ejecucion, id_)
        if run is None or run.Estado != "queued":
            return
        run.Estado = "running"
        session.commit()
        last = 0.0

        def progress(fraction: float) -> None:
            nonlocal last
            now = time.perf_counter()
            if now - last < PROGRESS_EVERY_S and fraction < 1:
                return
            last = now
            with engine.begin() as connection:
                connection.execute(
                    update(Ejecucion).where(Ejecucion.IdEjecucion == id_, Ejecucion.Estado == "running")
                    .values(Progreso=Decimal(f"{min(fraction, 0.999):.3f}"))
                )

        try:
            problem = load_problem(session, run.IdEscenario, run.flota)
            solution = solve(problem, run.Algoritmo, float(run.LimiteTiempoS), seed=1, on_progress=progress)
            session.refresh(run)
            store(session, run, solution)
            session.commit()
        except Exception as error:  # noqa: BLE001 - any failure ends the run as "failed", with its reason
            log.exception("Run %s failed", run_id(id_))
            session.rollback()
            session.execute(
                update(Ejecucion).where(Ejecucion.IdEjecucion == id_)
                .values(Estado="failed", Error=f"{type(error).__name__}: {error}"[:400])
            )
            session.commit()


def fail_interrupted_runs() -> int:
    """At startup: runs left queued or running by a previous process will never finish."""
    with get_engine().begin() as connection:
        result = connection.execute(
            update(Ejecucion).where(Ejecucion.Estado.in_(("queued", "running")))
            .values(Estado="failed", Error="Interrupted: the API stopped before the run finished")
        )
        return result.rowcount
