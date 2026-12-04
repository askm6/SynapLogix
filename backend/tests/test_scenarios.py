"""Generated scenarios (POST /scenarios/generate, DELETE /scenarios/{scenario_id}) and their orders."""
from __future__ import annotations

import time
from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.clock import now_mataro
from app.db.session import get_engine
from app.main import app
from tests.sequences import sequences_restored
from tests.test_api import db

pytestmark = db
S1 = {"name": "S1 Pequeño", "n_orders": 50, "mean_lines": 100, "max_units": 500, "seed": 101}
FEW_LINES = {"name": "Pocas líneas", "n_orders": 60, "mean_lines": 3, "max_units": 500, "seed": 7}


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def cleanup() -> Iterator[None]:
    """Deletes the scenarios (and so their orders and runs) a test creates, and resets the run identities and
    the scenario sequences."""
    with sequences_restored():
        with get_engine().begin() as connection:
            before = set(connection.execute(text("SELECT IdEscenario FROM Escenarios")).scalars())
            last_run = connection.execute(text("SELECT ISNULL(MAX(IdEjecucion), 0) FROM Ejecuciones")).scalar_one()
            last_route = connection.execute(text("SELECT ISNULL(MAX(IdRuta), 0) FROM Rutas")).scalar_one()
        yield
        with get_engine().begin() as connection:
            for scenario in set(connection.execute(text("SELECT IdEscenario FROM Escenarios")).scalars()) - before:
                connection.execute(text("DELETE FROM Escenarios WHERE IdEscenario = :id"), {"id": scenario})
            connection.execute(text(f"DBCC CHECKIDENT ('Ejecuciones', RESEED, {int(last_run)}) WITH NO_INFOMSGS"))
            connection.execute(text(f"DBCC CHECKIDENT ('Rutas', RESEED, {int(last_route)}) WITH NO_INFOMSGS"))


def generate(client: TestClient, body: dict) -> dict:
    response = client.post("/scenarios/generate", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def orders_and_lines(client: TestClient, scenario_id: str) -> tuple[list[dict], list[dict]]:
    orders = client.get("/orders", params={"scenario_id": scenario_id}).json()
    lines = client.get("/orders/lines", params={"scenario_id": scenario_id}).json()
    return orders, lines


def test_a_generated_scenario_follows_the_rules_of_the_core_generator(client: TestClient, cleanup: None):
    summary = generate(client, S1)
    assert summary["scenario_id"].startswith("GEN") and len(summary["scenario_id"]) == 7
    assert (summary["name"], summary["type"], summary["seed"], summary["n_orders"]) == ("S1 Pequeño", "training", 101, 50)
    orders, lines = orders_and_lines(client, summary["scenario_id"])
    assert len(orders) == 50 and len(lines) == summary["n_lines"]
    assert sum(line["quantity"] for line in lines) == summary["total_units"]
    # The totals stored with the scenario (migration 0009) are those of its rows, here and in the list.
    listed = next(s for s in client.get("/scenarios").json() if s["scenario_id"] == summary["scenario_id"])
    assert listed == summary
    for order in orders:
        own = [line["quantity"] for line in lines if line["order_id"] == order["order_id"]]
        assert (order["n_lines"], order["units"]) == (len(own), sum(own))
    assert [o["order_id"] for o in orders] == [f"ORD{i:04d}" for i in range(1, 51)]
    today = now_mataro().date()  # dated today in Mataró or the day before
    assert {o["order_date"] for o in orders} <= {today.isoformat(), (today - timedelta(days=1)).isoformat()}
    assert summary["created_at"][:10] == today.isoformat()
    assert all(1 <= int(o["customer_id"]) <= 120 and o["destination_id"] != "D000" for o in orders)
    by_order = defaultdict(list)
    for line in lines:
        by_order[line["order_id"]].append(line)
        assert 1 <= line["quantity"] <= 500
    for order_lines in by_order.values():
        assert 50 <= len(order_lines) <= 150, "mean_lines ± 50 %"
        assert [line["line_number"] for line in order_lines] == list(range(1, len(order_lines) + 1))
        assert len({line["product_id"] for line in order_lines}) == len(order_lines), "distinct products"
    products = {p["product_id"] for p in client.get("/products").json()}
    destinations = {d["destination_id"] for d in client.get("/destinations").json()}
    assert {line["product_id"] for line in lines} <= products and {o["destination_id"] for o in orders} <= destinations


def test_the_same_seed_gives_the_same_scenario(client: TestClient, cleanup: None):
    first, second = generate(client, S1), generate(client, {**S1, "name": "again"})
    other = generate(client, {**S1, "seed": 102})
    assert second["scenario_id"] != first["scenario_id"]

    def content(scenario_id: str) -> tuple[list, list]:
        orders, lines = orders_and_lines(client, scenario_id)
        return [{k: v for k, v in o.items() if k != "scenario_id"} for o in orders], lines

    assert content(first["scenario_id"]) == content(second["scenario_id"])
    assert content(first["scenario_id"]) != content(other["scenario_id"])


def test_scenarios_are_listed_newest_first_with_the_class_scenario_last(client: TestClient, cleanup: None):
    first, second = generate(client, FEW_LINES), generate(client, FEW_LINES)
    listed = client.get("/scenarios").json()
    ids = [s["scenario_id"] for s in listed]
    assert ids.index(second["scenario_id"]) < ids.index(first["scenario_id"]) and ids[-1] == "BDIA"
    assert next(s for s in listed if s["scenario_id"] == first["scenario_id"]) == first


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"n_orders": 0}, "n_orders"),
        ({"n_orders": 5001}, "n_orders"),
        ({"mean_lines": 501}, "mean_lines"),
        ({"max_units": 0}, "max_units"),
        ({"seed": -1}, "seed"),
        ({"name": "   "}, "name"),
        ({"type": "real"}, "type"),
    ],
)
def test_invalid_parameters_are_rejected(client: TestClient, change: dict, field: str):
    before = len(client.get("/scenarios").json())
    response = client.post("/scenarios/generate", json={**S1, **change})
    assert response.status_code == 422 and response.json()["detail"]["field"] == field
    assert len(client.get("/scenarios").json()) == before


def test_a_generated_scenario_can_be_optimized(client: TestClient, cleanup: None):
    """With 1 to 4 products per order most orders can be delivered in time; the rest are reported."""
    scenario = generate(client, FEW_LINES)
    response = client.post("/optimize", json={"scenario_id": scenario["scenario_id"], "fleet_id": "F001",
                                              "algorithm": "metaheuristic", "time_limit_s": 2})
    run_id = response.json()["run_id"]
    while (detail := client.get(f"/results/{run_id}").json())["status"] not in ("done", "failed"):
        time.sleep(0.2)
    assert detail["status"] == "done", detail.get("error")
    assert detail["scenario_name"] == "Pocas líneas" and detail["validation_errors"] == []
    kpis, stops, infeasible = detail["kpis"], detail["stops"], detail["infeasible"]
    assert kpis["orders_served"] == len(stops) > 0 and kpis["orders_served"] + kpis["orders_infeasible"] == 60
    orders, _ = orders_and_lines(client, scenario["scenario_id"])
    destination = {o["order_id"]: o["destination_id"] for o in orders}
    assert Counter(s["order_id"] for s in stops) + Counter(i["order_id"] for i in infeasible) == Counter(destination.keys())
    assert all(s["destination_id"] == destination[s["order_id"]] for s in stops)
    assert all(i["destination_id"] == destination[i["order_id"]] for i in infeasible)


def test_deleting_a_scenario_deletes_its_orders_and_runs(client: TestClient, cleanup: None):
    scenario = generate(client, FEW_LINES)
    scenario_id = scenario["scenario_id"]
    run_id = client.post("/optimize", json={"scenario_id": scenario_id, "fleet_id": "F001",
                                            "algorithm": "clarke_wright", "time_limit_s": 1}).json()["run_id"]
    while client.get(f"/results/{run_id}").json()["status"] not in ("done", "failed"):
        time.sleep(0.2)
    assert client.delete(f"/scenarios/{scenario_id}").status_code == 204
    assert client.get("/orders", params={"scenario_id": scenario_id}).status_code == 404
    assert client.get(f"/results/{run_id}").status_code == 404
    with get_engine().connect() as connection:
        left = connection.execute(text(
            "SELECT (SELECT COUNT(*) FROM PedidosEscenario WHERE IdEscenario = :id) + "
            "(SELECT COUNT(*) FROM LineasPedidoEscenario WHERE IdEscenario = :id)"), {"id": scenario_id}).scalar_one()
    assert left == 0


def test_the_class_scenario_and_busy_scenarios_cannot_be_deleted(client: TestClient, cleanup: None):
    assert client.delete("/scenarios/BDIA").status_code == 409
    assert client.delete("/scenarios/GEN9999").status_code == 404
    scenario_id = generate(client, FEW_LINES)["scenario_id"]
    with get_engine().begin() as connection:
        connection.execute(text("INSERT INTO Ejecuciones (IdEscenario, IdFlota, Algoritmo, LimiteTiempoS, Estado) "
                                "VALUES (:id, 1, 'ortools', 5, 'running')"), {"id": scenario_id})
    response = client.delete(f"/scenarios/{scenario_id}")
    assert response.status_code == 409 and response.json()["detail"]["field"] == "scenario_id"


def test_a_deleted_scenario_identifier_is_never_given_again(client: TestClient, cleanup: None):
    """The interface caches orders by scenario: a new scenario must never take a deleted one's identifier."""
    first = generate(client, FEW_LINES)["scenario_id"]
    assert client.delete(f"/scenarios/{first}").status_code == 204
    second = generate(client, FEW_LINES)["scenario_id"]
    assert second != first and int(second[3:]) == int(first[3:]) + 1


def test_the_metaheuristic_uses_the_scenario_seed(client: TestClient, cleanup: None):
    """As the interface's mock solver: the scenario's seed, or 1 for scenarios without one (BDIA)."""
    from sqlalchemy.orm import Session

    from app.db.models import ConfiguracionFlota
    from app.optim.runs import load_problem

    scenario_id = generate(client, {**FEW_LINES, "seed": 4242})["scenario_id"]
    with Session(get_engine()) as session:
        fleet = session.get(ConfiguracionFlota, 1)
        assert fleet is not None
        assert load_problem(session, scenario_id, fleet).seed == 4242
        assert load_problem(session, "BDIA", fleet).seed == 1
