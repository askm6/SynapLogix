"""Imports (POST /products/import, /destinations/import, /orders/import): upsert into the imported catalog,
row-by-row errors as on the import screen, imported scenarios and their optimization."""
from __future__ import annotations

import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.clock import now_mataro
from app.db.session import get_engine
from app.main import app
from tests.sequences import sequences_restored
from tests.test_api import db

pytestmark = db
PRODUCT = {"product_id": "T-P1", "name": "Yogur test", "sale_price": 1.25, "manufacturing_days": 1, "shelf_life_days": 10}
DESTINATION = {"destination_id": "T-D1", "name": "Girona test", "latitude": 41.9794, "longitude": 2.8214}


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def cleanup() -> Iterator[None]:
    """Removes what a test imports or creates and resets the run identities and scenario sequences."""
    with sequences_restored():
        with get_engine().begin() as connection:
            scenarios = set(connection.execute(text("SELECT IdEscenario FROM Escenarios")).scalars())
            last_run = connection.execute(text("SELECT ISNULL(MAX(IdEjecucion), 0) FROM Ejecuciones")).scalar_one()
            last_route = connection.execute(text("SELECT ISNULL(MAX(IdRuta), 0) FROM Rutas")).scalar_one()
        yield
        with get_engine().begin() as connection:
            for scenario in set(connection.execute(text("SELECT IdEscenario FROM Escenarios")).scalars()) - scenarios:
                connection.execute(text("DELETE FROM Escenarios WHERE IdEscenario = :id"), {"id": scenario})
            connection.execute(text("DELETE FROM ProductosImportados WHERE IdProducto LIKE 'T-%' OR IdProducto = '25'"))
            connection.execute(text("DELETE FROM DestinosImportados WHERE IdDestino LIKE 'T-%'"))
            connection.execute(text(f"DBCC CHECKIDENT ('Ejecuciones', RESEED, {int(last_run)}) WITH NO_INFOMSGS"))
            connection.execute(text(f"DBCC CHECKIDENT ('Rutas', RESEED, {int(last_route)}) WITH NO_INFOMSGS"))


def class_rows(table: str) -> int:
    with get_engine().connect() as connection:
        return connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()


# ----------------------------------------------------------------------------------------------- products
def test_products_are_added_and_updated_without_touching_the_class_table(client: TestClient):
    class_25 = next(p for p in client.get("/products").json() if p["product_id"] == "25")
    replaced = {**class_25, "name": "Producto 25 importado", "shelf_life_days": 99}
    response = client.post("/products/import", json=[PRODUCT, replaced])
    assert response.json() == {"dataset": "products", "imported": 2, "errors": []}
    products = client.get("/products").json()
    assert len(products) == 10_001 and products[-1] == PRODUCT
    assert next(p for p in products if p["product_id"] == "25") == replaced
    # Importing again updates: no duplicate.
    assert client.post("/products/import", json=[{**PRODUCT, "sale_price": "2.5"}]).json()["imported"] == 1
    products = client.get("/products").json()
    assert len(products) == 10_001 and products[-1]["sale_price"] == 2.5
    assert class_rows("Productos") == 10_000, "the class table is never changed"


def test_invalid_product_rows_are_reported_with_their_file_row_and_nothing_is_imported(client: TestClient):
    rows = [
        PRODUCT,
        {**PRODUCT, "product_id": "T-P2", "name": "  "},
        {**PRODUCT, "product_id": "T-P3", "sale_price": "abc"},
        {**PRODUCT, "product_id": "T-P4", "shelf_life_days": 0},
        {**PRODUCT, "product_id": "T-P5", "manufacturing_days": 1.5},
        PRODUCT,
    ]
    result = client.post("/products/import", json=rows).json()
    assert result["imported"] == 0
    assert result["errors"] == [
        {"row": 3, "field": "name", "code": "empty"},
        {"row": 4, "field": "sale_price", "code": "invalid_number", "value": "abc"},
        {"row": 5, "field": "shelf_life_days", "code": "not_positive", "value": "0"},
        {"row": 6, "field": "manufacturing_days", "code": "invalid_number", "value": "1.5"},
        {"row": 7, "field": "product_id", "code": "duplicate", "value": "T-P1"},
    ]
    assert "T-P1" not in {p["product_id"] for p in client.get("/products").json()}


def test_a_missing_column_is_reported_on_the_header_row(client: TestClient):
    rows = [{k: v for k, v in PRODUCT.items() if k != "shelf_life_days"}]
    assert client.post("/products/import", json=rows).json()["errors"] == [
        {"row": 1, "field": "shelf_life_days", "code": "missing_column"}
    ]


def test_identifiers_longer_than_the_database_allows_are_rejected(client: TestClient):
    response = client.post("/products/import", json=[{**PRODUCT, "product_id": "T-" + "x" * 30}])
    assert response.status_code == 422 and response.json()["detail"]["field"] == "product_id"


# ------------------------------------------------------------------------------------------- destinations
def test_destinations_are_added_and_the_depot_is_never_replaced(client: TestClient):
    depot = {"destination_id": "D000", "name": "Otro depósito", "latitude": 40.0, "longitude": -3.0}
    result = client.post("/destinations/import", json=[{**DESTINATION, "km_from_mataro": 70}, depot]).json()
    assert result == {"dataset": "destinations", "imported": 1, "errors": []}
    destinations = client.get("/destinations").json()
    assert destinations[0]["name"] == "Mataró (depósito)" and len(destinations) == 1 + 1_500 + 1
    assert destinations[-1] == {**DESTINATION, "km_from_mataro": 70.0}
    assert class_rows("Destinos") == 1_500


def test_coordinates_out_of_range_are_invalid(client: TestClient):
    result = client.post("/destinations/import", json=[{**DESTINATION, "latitude": 95}]).json()
    assert result["imported"] == 0
    assert result["errors"] == [{"row": 2, "field": "latitude", "code": "invalid_number", "value": "95"}]


# ------------------------------------------------------------------------------------------------- orders
def orders_body(orders: list[dict], lines: list[dict], name: str = "Pedidos de prueba") -> dict:
    return {"scenario": {"name": name, "type": "real"}, "orders": orders, "order_lines": lines}


TODAY = now_mataro().date().isoformat()  # runs plan from now: orders placed today can still be delivered
ORDERS = [
    {"order_id": "A-2", "order_date": TODAY, "customer_id": "C001", "destination_id": "T-D1"},
    {"order_id": "A-1", "order_date": TODAY, "customer_id": "C002", "destination_id": "25"},
]
LINES = [
    {"order_id": "A-2", "product_id": "T-P1", "quantity": 40},
    {"order_id": "A-1", "product_id": "T-P1", "quantity": 5},
    {"order_id": "A-2", "product_id": "7", "quantity": 3},
]


def test_an_imported_scenario_keeps_the_file_order_and_identifiers(client: TestClient):
    client.post("/products/import", json=[PRODUCT])
    client.post("/destinations/import", json=[DESTINATION])
    result = client.post("/orders/import", json=orders_body(ORDERS, LINES)).json()
    assert (result["dataset"], result["imported"], result["errors"]) == ("orders", 2, [])
    scenario = result["scenario"]
    assert scenario["scenario_id"].startswith("IMP") and scenario["type"] == "real" and scenario["seed"] is None
    assert (scenario["n_orders"], scenario["n_lines"], scenario["total_units"]) == (2, 3, 48)
    assert client.get("/scenarios").json()[0] == scenario
    orders = client.get("/orders", params={"scenario_id": scenario["scenario_id"]}).json()
    assert [o["order_id"] for o in orders] == ["A-2", "A-1"] and orders[0]["customer_id"] == "C001"
    assert [(o["n_lines"], o["units"]) for o in orders] == [(2, 43), (1, 5)], "each order's lines and units"
    lines = client.get("/orders/lines", params={"scenario_id": scenario["scenario_id"]}).json()
    assert [(l["order_id"], l["line_number"], l["product_id"]) for l in lines] == [
        ("A-2", 1, "T-P1"), ("A-2", 2, "7"), ("A-1", 1, "T-P1")]


def test_invalid_orders_and_lines_are_reported_and_no_scenario_is_created(client: TestClient):
    before = len(client.get("/scenarios").json())
    orders = [
        {"order_id": "B-1", "order_date": "2026-02-31", "customer_id": "C1", "destination_id": "25"},
        {"order_id": "B-2", "order_date": "2026-11-20", "customer_id": "C1", "destination_id": "NOPE"},
        {"order_id": "B-3", "order_date": "2026-11-20", "customer_id": "C1", "destination_id": "D000"},
    ]
    lines = [
        {"order_id": "B-1", "product_id": "7", "quantity": 2},
        {"order_id": "B-9", "product_id": "7", "quantity": 2},
        {"order_id": "B-1", "product_id": "NOPE", "quantity": 2},
        {"order_id": "B-1", "product_id": "7", "quantity": 1},
        {"order_id": "B-2", "product_id": "8", "quantity": -1},
    ]
    result = client.post("/orders/import", json=orders_body(orders, lines)).json()
    assert result["imported"] == 0 and result["scenario"] is None
    assert result["errors"] == [
        {"row": 2, "field": "order_date", "code": "invalid_date", "value": "2026-02-31"},
        {"row": 3, "field": "destination_id", "code": "unknown_id", "value": "NOPE"},
        {"row": 4, "field": "destination_id", "code": "unknown_id", "value": "D000"},
        {"row": 3, "field": "order_lines.order_id", "code": "unknown_id", "value": "B-9"},
        {"row": 4, "field": "order_lines.product_id", "code": "unknown_id", "value": "NOPE"},
        {"row": 6, "field": "order_lines.quantity", "code": "not_positive", "value": "-1"},
    ]
    assert len(client.get("/scenarios").json()) == before


def test_every_imported_order_needs_a_line(client: TestClient):
    result = client.post("/orders/import", json=orders_body(ORDERS[1:], [])).json()
    assert result["errors"] == [{"row": 2, "field": "order_id", "code": "empty", "value": "A-1"}]


def test_an_imported_scenario_can_be_optimized_with_imported_destinations(client: TestClient):
    """A product made in 1 day that lasts 10: both orders can be delivered, one of them to an imported town."""
    client.post("/products/import", json=[PRODUCT])
    client.post("/destinations/import", json=[DESTINATION])
    scenario_id = client.post("/orders/import", json=orders_body(ORDERS, LINES[:2])).json()["scenario"]["scenario_id"]
    run_id = client.post("/optimize", json={"scenario_id": scenario_id, "fleet_id": "F001",
                                            "algorithm": "ortools", "time_limit_s": 1}).json()["run_id"]
    while (detail := client.get(f"/results/{run_id}").json())["status"] not in ("done", "failed"):
        time.sleep(0.2)
    assert detail["status"] == "done", detail.get("error")
    assert detail["kpis"]["orders_served"] == 2 and detail["run"]["n_trucks"] == 1
    assert {(s["order_id"], s["destination_id"]) for s in detail["stops"]} == {("A-2", "T-D1"), ("A-1", "25")}


def test_a_product_repeated_on_distinct_lines_is_kept(client: TestClient):
    """REQ-01, AC-04: lines are identified by order and line number, never by product."""
    orders = [{"order_id": "O001", "order_date": "2026-11-20", "customer_id": "C1", "destination_id": "25"}]
    numbered = [{"order_id": "O001", "line_number": 1, "product_id": "7", "quantity": 20},
                {"order_id": "O001", "line_number": 2, "product_id": "7", "quantity": 30}]
    result = client.post("/orders/import", json=orders_body(orders, numbered)).json()
    assert result["errors"] == [] and result["scenario"]["total_units"] == 50
    lines = client.get("/orders/lines", params={"scenario_id": result["scenario"]["scenario_id"]}).json()
    assert lines == [{"order_id": "O001", "line_number": 1, "product_id": "7", "quantity": 20},
                     {"order_id": "O001", "line_number": 2, "product_id": "7", "quantity": 30}]

    # Without a line_number column the lines are numbered in file order; the repeat is still kept.
    unnumbered = [{k: v for k, v in line.items() if k != "line_number"} for line in numbered]
    result = client.post("/orders/import", json=orders_body(orders, unnumbered)).json()
    lines = client.get("/orders/lines", params={"scenario_id": result["scenario"]["scenario_id"]}).json()
    assert [(line["line_number"], line["quantity"]) for line in lines] == [(1, 20), (2, 30)]

    # Two lines with the same number are the duplicate.
    clash = [{**numbered[0]}, {**numbered[1], "line_number": 1}]
    errors = client.post("/orders/import", json=orders_body(orders, clash)).json()["errors"]
    assert errors == [{"row": 3, "field": "order_lines.line_number", "code": "duplicate", "value": "O001|1"}]
