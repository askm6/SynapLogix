"""
Optimization runs (CU-05): load a scenario from SQL Server, solve it, store the
result.

POST /optimize stores a run as "queued" and hands it to a single worker thread,
so runs execute one at a time in the order they were requested. The worker
marks it "running", writes its progress (0 to 1) at most twice a second, and
finally stores routes, stops, infeasible orders and indicators ("done"), or the
error ("failed"). The interface polls GET /results/{run_id} meanwhile.

The solving follows section 4.3 of the report, the same steps as the frontend's
mock solver (frontend/src/services/mocks/solver/solve.ts): infeasible orders
(ERR-04, ERR-05), the Clarke-Wright reference, then the simulated annealing or
OR-Tools within the time limit, the independent validator and the indicators.
Distances default to Haversine x 1.25 (ERR-06, approximate_distances).
A run can explicitly request local car-profile OSRM distances.

Real time and real fuel: a run is planned from the moment it is requested, in
Mataró time (no truck leaves before it; app/core/clock.py), and its costs are
its diesel: each truck burns the fleet's fuel_l_per_100km at the price of
diesel in Mataró when the run starts (app/services/fuel_prices.py). The run
keeps that price, so its results do not change when the price does. Its sales
are those of the orders it serves (quantity x sale price of each line), its
profit the sales minus the diesel, and its lost sales those of the orders no
truck can serve.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import TypeVar

from sqlalchemy import update
from sqlalchemy.orm import Session
from synaplogix.data import DEPOT
from synaplogix.models import Destination, Fleet, Order, Product
from synaplogix.routing import (
    DOES_NOT_FIT,
    Instance,
    clarke_wright,
    simulated_annealing,
    truck_lower_bound,
    validate_solution,
)

from app.api.catalog import catalog_destinations, catalog_products
from app.core.config import get_settings
from app.db import scenarios
from app.db.models import (
    ConfiguracionFlota,
    Ejecucion,
    Parada,
    PedidoInviable,
    Ruta,
)
from app.db.session import get_engine
from app.optim.distances import (
    DistanceProvider,
    DistanceProviderName,
    DistanceSource,
    HaversineProvider,
    HaversineSource,
)
from app.optim.ortools_vrp import solve_ortools
from app.optim.osrm_distances import (
    prepare_osrm_provider,
    request_osrm_table,
)
from app.services.fuel_prices import fuel_prices

log = logging.getLogger(__name__)
T = TypeVar("T")

REASONS = {DOES_NOT_FIT: "does_not_fit"}  # anything else is "would_expire"
PROGRESS_EVERY_S = 0.5

_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="optimizer")


def run_id(id_: int) -> str:
    return f"RUN{id_:04d}"


def parse_run_id(value: str) -> int | None:
    """'RUN0001' -> 1; None for anything that is not a run identifier."""
    digits = value[3:]
    return (
        int(digits) if value.startswith("RUN") and digits.isdigit() else None
    )


def route_id(run: str, truck: int) -> str:
    return f"{run}-R{truck:03d}"


# the problem
@dataclass
class Problem:
    orders: list[Order]
    products: dict[str, Product]
    destinations: dict[str, Destination]
    # its cost_per_km is the diesel: fuel_l_per_100km / 100 x fuel_price
    fleet: Fleet
    # of the metaheuristic: the scenario's seed, or 1 (as the interface's mock
    # solver)
    seed: int = 1
    not_before: datetime | None = (
        None  # no truck leaves before this Mataró time (None: the dates alone)
    )
    fuel_l_per_100km: float = 0.0
    fuel_price: float = 0.0  # EUR/L of diesel


def order_revenue(order: Order, products: dict[str, Product]) -> float:
    """Sales of an order: quantity x sale price of each of its lines."""
    return sum(
        line.quantity * products[line.product].sale_price
        for line in order.lines
    )


def load_problem(
    session: Session,
    scenario_id: str,
    fleet: ConfiguracionFlota,
    fuel_price: float = 0.0,
    not_before: datetime | None = None,
) -> Problem:
    """
    Orders, lines, products and destinations of a scenario (class or
    generated), as the core's data model, with the fleet's cost per km from its
    diesel consumption at `fuel_price` EUR/L.
    """
    scenario = scenarios.get(session, scenario_id)
    if scenario is None:
        raise ValueError(f"Unknown scenario {scenario_id}")
    lines = scenarios.lines_by_order(session, scenario)
    orders = [
        Order(
            id=o.order_id,
            order_date=o.order_date,
            customer=o.customer_id,
            destination=o.destination_id,
            lines=lines[o.order_id],
        )
        for o in scenarios.orders(session, scenario)
        if lines.get(o.order_id)
    ]
    # The catalog of the API (class plus imported rows), read whole: it is
    # small, and an IN list would
    # exceed SQL Server's 2,100 parameters.
    product_ids = {line.product for order in orders for line in order.lines}
    products = {
        p.product_id: Product(
            p.product_id,
            p.name,
            p.sale_price,
            p.manufacturing_days,
            p.shelf_life_days,
        )
        for p in catalog_products(session)
        if p.product_id in product_ids
    }
    destination_ids = {o.destination for o in orders}
    destinations: dict[str, Destination] = {}
    for d in catalog_destinations(session):
        if (
            d.destination_id != DEPOT
            and d.destination_id not in destination_ids
        ):
            continue
        if d.latitude is None or d.longitude is None:
            # AC-05: distances are not invented for a destination without
            # coordinates.
            raise ValueError(
                f"Destination {d.destination_id} ({d.name}) has no GPS"
                " coordinates: distances to it cannot be computed"
            )
        destinations[d.destination_id] = Destination(
            d.destination_id, d.name, d.latitude, d.longitude
        )
    consumption = float(fleet.ConsumoLitros100Km)
    return Problem(
        orders,
        products,
        destinations,
        Fleet(
            fleet.CapacidadUnidades,
            float(fleet.VelocidadKmh),
            consumption / 100 * fuel_price,
            (
                float(fleet.HorasMaxConduccion)
                if fleet.HorasMaxConduccion is not None
                else None
            ),
        ),
        scenario.Semilla if scenario.Semilla is not None else 1,
        not_before,
        consumption,
        fuel_price,
    )


# the solution
@dataclass
class Solution:
    instance: Instance
    routes: list[list[str]]
    infeasible: dict[str, str]
    feasible: list[str]
    validation_errors: list[str]
    computation_time_s: float
    distance_source: DistanceSource
    fallback: bool = False
    revenue: dict[str, float] = field(
        default_factory=dict
    )  # sales of each order


def solve(
    problem: Problem,
    algorithm: str,
    seconds: float,
    seed: int | None = None,
    on_progress: Callable[[float], None] = lambda fraction: None,
    *,
    distance_provider: DistanceProvider | None = None,
) -> Solution:
    """Solve and validate using one shared distance matrix."""
    started = time.perf_counter()
    provider = (
        distance_provider
        if distance_provider is not None
        else HaversineProvider()
    )
    distances = provider.build(problem.destinations)
    distance_source = provider.describe(distances)
    inst = Instance.build(
        problem.orders,
        problem.products,
        distances,
        problem.fleet,
        problem.not_before,
    )
    infeasible = inst.infeasible_orders()
    feasible = [o.id for o in problem.orders if o.id not in infeasible]
    on_progress(0.02)
    directed = not isinstance(distance_source, HaversineSource) and any(
        km != distances[target, origin]
        for (origin, target), km in distances.items()
    )
    routes = clarke_wright(inst, feasible, directed=directed)
    fallback = False
    if algorithm == "metaheuristic":
        routes = simulated_annealing(
            inst,
            routes,
            seconds,
            problem.seed if seed is None else seed,
            on_progress=lambda f: on_progress(0.05 + 0.95 * f),
        )
    elif algorithm == "ortools":
        found = _with_clock(
            lambda: solve_ortools(inst, feasible, routes, seconds),
            seconds,
            on_progress,
        )
        if found is None:
            # ERR-07: no solution within the limit, keep the Clarke-Wright
            # reference
            fallback = True
        else:
            routes = found
    on_progress(1.0)
    return Solution(
        instance=inst,
        routes=routes,
        infeasible=infeasible,
        feasible=feasible,
        validation_errors=validate_solution(inst, routes, feasible),
        computation_time_s=time.perf_counter() - started,
        distance_source=distance_source,
        fallback=fallback,
        revenue={
            o.id: order_revenue(o, problem.products) for o in problem.orders
        },
    )


def _with_clock(
    work: Callable[[], T], seconds: float, on_progress: Callable[[float], None]
) -> T:
    """
    Runs `work` (OR-Tools, which reports no progress) while a timer reports the
    elapsed fraction.
    """
    done = threading.Event()

    def tick() -> None:
        start = time.perf_counter()
        while not done.wait(PROGRESS_EVERY_S):
            on_progress(
                0.05 + 0.95 * min(1.0, (time.perf_counter() - start) / seconds)
            )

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


def store(
    session: Session,
    run: Ejecucion,
    solution: Solution,
    problem: Problem,
    price_status: str = "reference",
) -> None:
    """
    Writes routes, stops, infeasible orders and indicators of a finished run,
    with each truck's diesel (litres and cost) and sales, and the run's totals
    and profit.
    """
    inst, fleet = solution.instance, solution.instance.fleet
    litres_per_km = problem.fuel_l_per_100km / 100
    total_km = total_hours = load_sum = margin_sum = served_revenue = 0.0
    n_stops = 0
    for truck, route in enumerate(solution.routes, 1):
        _, km, arrivals = inst.evaluate(route)
        units = sum(inst.units[o] for o in route)
        duration = inst.with_rest_breaks(inst.hours(km))
        departure = max(inst.departure[o] for o in route)
        revenue = sum(solution.revenue.get(o, 0.0) for o in route)
        ruta = Ruta(
            NumeroCamion=truck,
            Km=Decimal(f"{km:.1f}"),
            DuracionH=Decimal(f"{duration:.1f}"),
            Unidades=units,
            FactorCarga=Decimal(f"{units / fleet.capacity_units:.3f}"),
            Salida=_second(departure),
            Regreso=_second(departure + timedelta(hours=duration)),
            LitrosCombustible=Decimal(f"{km * litres_per_km:.1f}"),
            CosteCombustible=Decimal(f"{km * fleet.cost_per_km:.2f}"),
            Ingresos=Decimal(f"{revenue:.2f}"),
        )
        for k, (order, arrival) in enumerate(zip(route, arrivals), 1):
            margin = (inst.deadline[order] - arrival).total_seconds() / 3600
            ruta.paradas.append(
                Parada(
                    Orden=k,
                    IdPedido=order,
                    IdDestino=inst.destination[order],
                    LlegadaEstimada=_second(arrival),
                    MargenCaducidadH=Decimal(f"{margin:.1f}"),
                )
            )
            margin_sum += margin
            n_stops += 1
        run.rutas.append(ruta)
        total_km += km
        total_hours += duration
        load_sum += units / fleet.capacity_units
        served_revenue += revenue
    for order, reason in solution.infeasible.items():
        run.inviables.append(
            PedidoInviable(
                IdPedido=order,
                Motivo=REASONS.get(reason, "would_expire"),
                Unidades=inst.units[order],
            )
        )
    n = len(solution.routes)
    run.NumCamiones = n
    run.KmTotales = Decimal(f"{total_km:.1f}")
    fuel_cost = total_km * fleet.cost_per_km
    run.CosteTotal = Decimal(f"{fuel_cost:.2f}")
    run.ConsumoLitros100Km = Decimal(f"{problem.fuel_l_per_100km:.2f}")
    run.PrecioGasoleo = Decimal(f"{problem.fuel_price:.3f}")
    run.OrigenPrecio = price_status
    run.LitrosCombustible = Decimal(f"{total_km * litres_per_km:.1f}")
    run.Ingresos = Decimal(f"{served_revenue:.2f}")
    run.IngresosPerdidos = Decimal(
        f"{sum(solution.revenue.get(o, 0.0) for o in solution.infeasible):.2f}"
    )
    run.Beneficio = Decimal(f"{served_revenue - fuel_cost:.2f}")
    run.HorasTotales = Decimal(f"{total_hours:.1f}")
    run.FactorCargaMedio = Decimal(f"{load_sum / n:.3f}") if n else Decimal(0)
    run.MargenCaducidadMedioH = (
        Decimal(f"{margin_sum / n_stops:.1f}") if n_stops else Decimal(0)
    )
    run.PedidosServidos = n_stops
    run.NumPedidosInviables = len(solution.infeasible)
    run.CotaInferiorCamiones = truck_lower_bound(inst, solution.feasible)
    run.TiempoCalculoS = Decimal(f"{solution.computation_time_s:.3f}")
    run.ErroresValidacion = json.dumps(
        solution.validation_errors, ensure_ascii=False
    )
    run.OrigenDistancias = json.dumps(asdict(solution.distance_source))
    run.Mensaje = None
    if solution.fallback:
        run.Mensaje = "fallback_reference"
    elif isinstance(solution.distance_source, HaversineSource):
        run.Mensaje = "approximate_distances"
    run.Progreso = Decimal(1)
    run.Estado = "done"


# execution
def submit(
    id_: int, provider_name: DistanceProviderName = "haversine",
) -> None:
    """Queue a stored run and its provider for the worker thread."""
    _worker.submit(execute, id_, provider_name)


def execute(
    id_: int, provider_name: DistanceProviderName = "haversine",
) -> None:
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
                    update(Ejecucion)
                    .where(
                        Ejecucion.IdEjecucion == id_,
                        Ejecucion.Estado == "running",
                    )
                    .values(Progreso=Decimal(f"{min(fraction, 0.999):.3f}"))
                )

        try:
            # Planned from the moment it was requested (Mataró time), with the
            # diesel price of now.
            price = fuel_prices.current()
            problem = load_problem(
                session,
                run.IdEscenario,
                run.flota,
                price.diesel,
                run.FechaCreacion,
            )
            # ends the read transaction: no connection is held while solving
            session.commit()
            provider: DistanceProvider | None = None
            if provider_name == "osrm":
                settings = get_settings()
                provider = prepare_osrm_provider(
                    problem.destinations,
                    partial(
                        request_osrm_table, settings.osrm_host,
                        settings.osrm_port, timeout=settings.osrm_timeout_s,
                        max_response_bytes=settings.osrm_max_response_bytes,
                    ),
                    data_origin="local_osrm",
                    max_locations=settings.osrm_max_locations,
                    snap_limit_m=settings.osrm_snap_limit_m,
                    bounds=settings.osrm_bounds,
                )
            solution = solve(
                problem,
                run.Algoritmo,
                float(run.LimiteTiempoS),
                on_progress=progress,
                distance_provider=provider,
            )
            session.refresh(run)
            store(session, run, solution, problem, price.status)
            session.commit()
        except (
            Exception
        ) as error:  # noqa: BLE001
            # any failure ends the run as "failed", with its reason
            log.exception("Run %s failed", run_id(id_))
            session.rollback()
            session.execute(
                update(Ejecucion)
                .where(Ejecucion.IdEjecucion == id_)
                .values(
                    Estado="failed",
                    Error=f"{type(error).__name__}: {error}"[:400],
                )
            )
            session.commit()


def fail_interrupted_runs() -> int:
    """
    At startup: runs left queued or running by a previous process will never
    finish.
    """
    with get_engine().begin() as connection:
        result = connection.execute(
            update(Ejecucion)
            .where(Ejecucion.Estado.in_(("queued", "running")))
            .values(
                Estado="failed",
                Error="Interrupted: the API stopped before the run finished",
            )
        )
        return result.rowcount
