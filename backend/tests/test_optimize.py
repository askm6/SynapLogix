"""
Optimization runs and results (POST /optimize, GET /results, GET/DELETE
/results/{run_id}) and the solvers.
"""

from __future__ import annotations

import dataclasses
import time
from collections.abc import Iterator

import pytest
from app.api import optimize as optimize_api
from app.core.config import get_settings
from app.db.session import get_engine
from app.main import app
from app.optim import runs
from app.optim.distances import FixedMatrixProvider
from app.optim.ortools_vrp import repair
from app.optim.runs import Problem, parse_run_id, route_id, solve
from app.services.fuel_prices import DIESEL, FuelPrice, FuelReading
from fastapi.testclient import TestClient
from sqlalchemy import text
from synaplogix.data import (
    generate_orders,
    generate_products,
    load_destinations,
)
from synaplogix.models import Fleet
from synaplogix.routing import Instance, cost, distance_matrix, kpis

from tests.test_api import db

FLEET = Fleet(capacity_units=60_000, speed_kmh=70, cost_per_km=1.10)


class FixedPrice:
    """
    Stands in for the fuel price service: a live diesel price, without the
    ministry's service.
    """

    def __init__(self, diesel: float) -> None:
        self.diesel = diesel

    def current(self) -> FuelReading:
        return FuelReading(
            "Mataró",
            "live",
            None,
            None,
            1,
            [
                FuelPrice(
                    DIESEL,
                    "Gasoleo A",
                    self.diesel,
                    self.diesel,
                    self.diesel,
                    1,
                )
            ],
        )


ALGORITHMS = ("clarke_wright", "metaheuristic", "ortools")


@pytest.fixture(scope="module")
def s1() -> Problem:
    destinations = load_destinations()
    products = generate_products(200, 101)
    return Problem(
        generate_orders(50, destinations, products, seed=101),
        products,
        destinations,
        FLEET,
    )


# solvers (no database)
def test_run_and_route_ids():
    assert runs.run_id(7) == "RUN0007" and parse_run_id("RUN0007") == 7
    assert (
        parse_run_id("RUN") is None
        and parse_run_id("F001") is None
        and parse_run_id("RUN00a1") is None
    )
    assert route_id("RUN0007", 3) == "RUN0007-R003"


def test_clarke_wright_reproduces_the_core_reference(s1: Problem):
    solution = solve(s1, "clarke_wright", 1)
    indicators = kpis(solution.instance, solution.routes)
    assert (indicators["trucks"], indicators["km"]) == (
        24,
        35994.2,
    )  # reference_s1.json, section 7.3
    assert solution.validation_errors == [] and len(solution.infeasible) == 2


@pytest.mark.parametrize(
    "fleet", [FLEET, dataclasses.replace(FLEET, max_driving_hours=9)]
)
@pytest.mark.parametrize("algorithm", ["metaheuristic", "ortools"])
def test_the_search_never_loses_to_the_reference(
    s1: Problem, algorithm: str, fleet: Fleet
):
    problem = dataclasses.replace(s1, fleet=fleet)
    reference = solve(problem, "clarke_wright", 1)
    progress: list[float] = []
    solution = solve(
        problem, algorithm, 2, seed=101, on_progress=progress.append
    )
    assert solution.validation_errors == [] and not solution.fallback
    assert (
        cost(solution.instance, solution.routes)
        <= cost(reference.instance, reference.routes) + 1e-6
    )
    assert (
        progress == sorted(progress)
        and progress[0] == 0.02
        and progress[-1] == 1.0
    )
    assert sorted(o for r in solution.routes for o in r) == sorted(
        reference.feasible
    )


def test_repair_splits_a_late_route_into_feasible_pieces(s1: Problem):
    inst = Instance.build(
        s1.orders,
        s1.products,
        distance_matrix(s1.destinations),
        dataclasses.replace(FLEET, max_driving_hours=4),
    )
    feasible = [
        o.id for o in s1.orders if o.id not in inst.infeasible_orders()
    ]
    one_truck = [
        feasible
    ]  # everything on one truck: far too long and too heavy to be feasible
    assert not inst.evaluate(one_truck[0])[0]
    pieces = repair(inst, one_truck)
    assert all(inst.evaluate(piece)[0] for piece in pieces)
    assert [o for piece in pieces for o in piece] == feasible


# API (SQL Server)
@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def restore_runs() -> Iterator[None]:
    """
    Deletes the runs a test creates and resets the identities, so the next real
    run keeps its number.
    """
    with get_engine().begin() as connection:
        last_run: int = connection.execute(
            text("SELECT ISNULL(MAX(IdEjecucion), 0) FROM Ejecuciones")
        ).scalar_one()
        last_route: int = connection.execute(
            text("SELECT ISNULL(MAX(IdRuta), 0) FROM Rutas")
        ).scalar_one()
    yield
    with get_engine().begin() as connection:
        connection.execute(
            text("DELETE FROM Ejecuciones WHERE IdEjecucion > :last"),
            {"last": last_run},
        )
        connection.execute(
            text(
                f"DBCC CHECKIDENT ('Ejecuciones', RESEED, {int(last_run)})"
                " WITH NO_INFOMSGS"
            )
        )
        connection.execute(
            text(
                f"DBCC CHECKIDENT ('Rutas', RESEED, {int(last_route)}) WITH"
                " NO_INFOMSGS"
            )
        )


def wait(client: TestClient, run_id: str, timeout_s: float = 60) -> dict:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        detail = client.get(f"/results/{run_id}").json()
        assert 0 <= detail["progress"] <= 1
        if detail["status"] in ("done", "failed"):
            return detail
        time.sleep(0.2)
    raise AssertionError(f"{run_id} did not finish in {timeout_s} s")


def start(
    client: TestClient, algorithm: str = "clarke_wright", **overrides
) -> str:
    body = {
        "scenario_id": "BDIA",
        "fleet_id": "F001",
        "algorithm": algorithm,
        "time_limit_s": 2,
        **overrides,
    }
    response = client.post("/optimize", json=body)
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "queued"
    return response.json()["run_id"]


@db
def test_every_class_order_expires_before_it_is_ready(
    client: TestClient, restore_runs: None
):
    """
    DEC-03 applied literally: every class order has a product with a 15-day
    manufacturing time and another that expires sooner, so no order can be
    delivered in time (all 133 infeasible, would_expire).
    """
    detail = wait(client, start(client))
    assert (
        detail["status"] == "done"
        and detail["message"] == "approximate_distances"
    )
    assert (
        detail["kpis"]["orders_infeasible"] == 133
        and detail["kpis"]["orders_served"] == 0
    )
    assert {i["reason"] for i in detail["infeasible"]} == {"would_expire"}
    assert detail["routes"] == [] and detail["run"]["n_trucks"] == 0


@db
@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_a_feasible_run_is_stored_and_served_in_the_contract_shape(
    client: TestClient,
    restore_runs: None,
    monkeypatch: pytest.MonkeyPatch,
    algorithm: str,
):
    """
    The class orders with 30 more shelf-life days per product: every order can
    be delivered.
    """
    load = runs.load_problem

    def longer_shelf_life(*args, **kwargs):  # type: ignore[no-untyped-def]
        problem = load(*args, **kwargs)
        products = {
            k: dataclasses.replace(p, shelf_life_days=p.shelf_life_days + 30)
            for k, p in problem.products.items()
        }
        return dataclasses.replace(problem, products=products)

    monkeypatch.setattr(runs, "load_problem", longer_shelf_life)
    monkeypatch.setattr(runs, "fuel_prices", FixedPrice(1.5))
    run_id = start(client, algorithm)
    detail = wait(client, run_id)
    assert detail["status"] == "done", detail.get("error")
    assert set(detail) == {
        "run",
        "status",
        "progress",
        "message",
        "distance_source",
        "scenario_name",
        "fleet",
        "kpis",
        "routes",
        "stops",
        "infeasible",
        "validation_errors",
    }
    assert detail["distance_source"] == {
        "provider": "haversine",
        "factor": 1.25,
    }
    run, kpi, routes, stops = (
        detail["run"],
        detail["kpis"],
        detail["routes"],
        detail["stops"],
    )
    assert (
        detail["progress"] == 1
        and detail["validation_errors"] == []
        and detail["infeasible"] == []
    )
    assert (
        detail["scenario_name"] == "BDIADelivery"
        and detail["fleet"]["fleet_id"] == "F001"
    )
    assert (
        run["run_id"] == run_id
        and run["algorithm"] == algorithm
        and run["n_trucks"] == len(routes)
    )
    assert (
        run["n_trucks"] >= kpi["lower_bound"] == 14
    )  # 819,617 units / 60,000
    assert [r["truck_number"] for r in routes] == list(
        range(1, len(routes) + 1)
    )
    assert all(
        r["route_id"] == f"{run_id}-R{r['truck_number']:03d}"
        and 0 < r["load_factor"] <= 1
        for r in routes
    )
    assert all(r["return_at"] > r["departure_at"] for r in routes)
    assert run["total_km"] == pytest.approx(
        sum(r["km"] for r in routes), abs=0.1 * len(routes)
    )
    # Fuel: 32 L/100 km of diesel at 1.50 EUR/L; profit = sales of the orders
    # served - diesel.
    assert (
        kpi["fuel_l_per_100km"],
        kpi["fuel_price_eur_l"],
        kpi["fuel_price_status"],
    ) == (32.0, 1.5, "live")
    assert kpi["fuel_litres"] == pytest.approx(run["total_km"] * 0.32, abs=0.1)
    assert run["total_cost"] == pytest.approx(
        run["total_km"] * 0.32 * 1.5, abs=0.05
    )
    assert sum(r["fuel_litres"] for r in routes) == pytest.approx(
        kpi["fuel_litres"], abs=0.1 * len(routes)
    )
    assert sum(r["fuel_cost"] for r in routes) == pytest.approx(
        run["total_cost"], abs=0.01 * len(routes)
    )
    prices = {
        p["product_id"]: p["sale_price"]
        for p in client.get("/products").json()
    }
    sales = sum(
        line["quantity"] * prices[line["product_id"]]
        for line in client.get(
            "/orders/lines", params={"scenario_id": "BDIA"}
        ).json()
    )
    assert (
        kpi["revenue"] == pytest.approx(sales, abs=0.01)
        and kpi["lost_revenue"] == 0
    )
    assert sum(r["revenue"] for r in routes) == pytest.approx(
        sales, abs=0.01 * len(routes)
    )
    assert kpi["profit"] == pytest.approx(
        kpi["revenue"] - run["total_cost"], abs=0.01
    )
    assert kpi["orders_served"] == len(stops) == 133 and sorted(
        int(s["order_id"]) for s in stops
    ) == list(range(1, 134))
    assert sum(r["units"] for r in routes) == 819_617
    assert all(
        s["expiry_margin_h"] >= 0 and "T" in s["estimated_arrival"]
        for s in stops
    )
    assert client.get("/results").json()[0] == run

    assert client.delete(f"/results/{run_id}").status_code == 204
    assert client.get(f"/results/{run_id}").status_code == 404
    with get_engine().connect() as connection:
        left = connection.execute(
            text("SELECT COUNT(*) FROM Rutas WHERE IdEjecucion = :id"),
            {"id": parse_run_id(run_id)},
        )
        assert (
            left.scalar_one() == 0
        ), "routes and stops are deleted with the run"


@db
@pytest.mark.parametrize("fallback", [False, True])
def test_fixed_distances_are_stored_without_haversine_notice(
    client: TestClient,
    restore_runs: None,
    monkeypatch: pytest.MonkeyPatch,
    fallback: bool,
):
    solve = runs.solve

    def solve_with_fixed_distances(problem, algorithm, seconds, **kwargs):
        matrix = distance_matrix(problem.destinations)
        kwargs["distance_provider"] = FixedMatrixProvider(matrix)
        return solve(problem, algorithm, seconds, **kwargs)

    monkeypatch.setattr(runs, "solve", solve_with_fixed_distances)
    monkeypatch.setattr(runs, "fuel_prices", FixedPrice(1.5))
    if fallback:
        monkeypatch.setattr(runs, "solve_ortools", lambda *_: None)
    algorithm = "ortools" if fallback else "clarke_wright"
    detail = wait(client, start(client, algorithm))
    assert detail["status"] == "done", detail.get("error")
    source = detail["distance_source"]
    assert set(source) == {"provider", "matrix_sha256"}
    assert source["provider"] == "fixed_matrix"
    assert len(source["matrix_sha256"]) == 64
    if fallback:
        assert detail["message"] == "fallback_reference"
    else:
        assert "message" not in detail


@db
def test_existing_result_does_not_infer_a_distance_source(
    client: TestClient,
    restore_runs: None,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(runs, "fuel_prices", FixedPrice(1.5))
    run_id = start(client)
    assert wait(client, run_id)["status"] == "done"
    with get_engine().begin() as connection:
        connection.execute(
            text(
                "UPDATE Ejecuciones SET OrigenDistancias = NULL "
                "WHERE IdEjecucion = :id"
            ),
            {"id": parse_run_id(run_id)},
        )

    response = client.get(f"/results/{run_id}")
    assert response.status_code == 200
    assert response.json()["message"] == "approximate_distances"
    assert "distance_source" not in response.json()


@db
@pytest.mark.parametrize(
    ("body", "status", "field"),
    [
        ({"algorithm": "genetic"}, 422, "algorithm"),
        ({"time_limit_s": 0}, 422, "time_limit_s"),
        ({"seed": 3}, 422, "seed"),
        ({"scenario_id": "GEN0001"}, 404, "scenario_id"),
        ({"fleet_id": "F999"}, 404, "fleet_id"),
        ({"fleet_id": "X"}, 404, "fleet_id"),
    ],
)
def test_invalid_requests_are_rejected(
    client: TestClient, body: dict, status: int, field: str
):
    request = {
        "scenario_id": "BDIA",
        "fleet_id": "F001",
        "algorithm": "clarke_wright",
        "time_limit_s": 5,
        **body,
    }
    response = client.post("/optimize", json=request)
    assert (
        response.status_code == status
        and response.json()["detail"]["field"] == field
    )


@db
def test_a_full_queue_is_a_429(
    client: TestClient,
    restore_runs: None,
    monkeypatch: pytest.MonkeyPatch,
):
    """The public demo caps pending runs so nobody can fill the worker."""
    with get_engine().begin() as connection:
        connection.execute(
            text(
                "INSERT INTO Ejecuciones (IdEscenario, IdFlota, Algoritmo,"
                " LimiteTiempoS, Estado) VALUES ('BDIA', 1, 'ortools', 5,"
                " 'running')"
            )
        )
    limited = get_settings().model_copy(update={"max_active_runs": 1})
    monkeypatch.setattr(optimize_api, "get_settings", lambda: limited)
    response = client.post(
        "/optimize",
        json={
            "scenario_id": "BDIA",
            "fleet_id": "F001",
            "algorithm": "clarke_wright",
            "time_limit_s": 2,
        },
    )
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "30"
    assert response.json()["detail"]["field"] is None


@db
def test_unknown_and_unfinished_runs(client: TestClient, restore_runs: None):
    assert client.get("/results/RUN9999").status_code == 404
    assert client.delete("/results/nothing").status_code == 404
    with get_engine().begin() as connection:
        id_: int = connection.execute(
            text(
                "INSERT INTO Ejecuciones (IdEscenario, IdFlota, Algoritmo,"
                " LimiteTiempoS, Estado) OUTPUT INSERTED.IdEjecucion VALUES"
                " ('BDIA', 1, 'ortools', 5, 'running')"
            )
        ).scalar_one()
    detail = client.get(f"/results/{runs.run_id(id_)}").json()
    assert (
        detail["status"] == "running"
        and detail["kpis"] is None
        and "message" not in detail
    )
    assert runs.run_id(id_) not in [
        r["run_id"] for r in client.get("/results").json()
    ], "only finished runs"
    assert client.delete(f"/results/{runs.run_id(id_)}").status_code == 409
    # A restart marks it as failed: it would never finish.
    assert runs.fail_interrupted_runs() >= 1
    detail = client.get(f"/results/{runs.run_id(id_)}").json()
    assert detail["status"] == "failed" and detail["error"].startswith(
        "Interrupted"
    )
    assert client.delete(f"/results/{runs.run_id(id_)}").status_code == 204
