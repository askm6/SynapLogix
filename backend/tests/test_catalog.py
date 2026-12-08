"""Catalog reads (GET /products, /destinations, /scenarios, /orders, /orders/lines) on the class database."""
from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.test_api import db


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@db
def test_products(client: TestClient):
    products = client.get("/products").json()
    assert len(products) == 10_000
    first = products[0]
    assert set(first) == {"product_id", "name", "sale_price", "manufacturing_days", "shelf_life_days"}
    assert first["product_id"] == "1" and isinstance(first["sale_price"], float)
    assert all(p["shelf_life_days"] > 0 and p["manufacturing_days"] >= 0 for p in products)


@db
def test_destinations_include_the_depot_and_name_each_address(client: TestClient):
    destinations = client.get("/destinations").json()
    assert len(destinations) == 1 + 1_500
    assert destinations[0] == {
        "destination_id": "D000",
        "name": "Mataró (depósito)",
        "latitude": 41.5381,
        "longitude": 2.4447,
        "km_from_mataro": None,
    }
    first = destinations[1]
    assert first["destination_id"] == "1"
    assert first["name"] == "Calle 1, Ciudad 1 (Álava)"
    assert 35.9 <= first["latitude"] <= 43.9 and -9.4 <= first["longitude"] <= 3.4


@db
def test_the_class_orders_form_one_real_scenario(client: TestClient):
    assert client.get("/scenarios").json() == [
        {
            "scenario_id": "BDIA",
            "name": "BDIADelivery",
            "type": "real",
            "seed": None,
            "created_at": "2026-11-25T17:26:37",
            "n_orders": 133,
            "n_lines": 17_689,
            "total_units": 819_617,
        }
    ]


@db
def test_orders_of_the_scenario(client: TestClient):
    orders = client.get("/orders", params={"scenario_id": "BDIA"}).json()
    assert len(orders) == 133
    assert orders[0] == {
        "order_id": "1",
        "scenario_id": "BDIA",
        "order_date": "2026-11-25",
        "customer_id": "151",
        "destination_id": "354",
        "n_lines": 133,
        "units": 6_001,
    }
    # Each order's totals match its lines, and add up to the scenario's.
    lines = client.get("/orders/lines", params={"scenario_id": "BDIA"}).json()
    totals: dict[str, list[int]] = {}
    for line in lines:
        total = totals.setdefault(line["order_id"], [0, 0])
        total[0] += 1
        total[1] += line["quantity"]
    assert {o["order_id"]: [o["n_lines"], o["units"]] for o in orders} == totals
    assert sum(o["n_lines"] for o in orders) == 17_689 and sum(o["units"] for o in orders) == 819_617


@db
def test_order_lines_keep_repeated_products_apart(client: TestClient):
    lines = client.get("/orders/lines", params={"scenario_id": "BDIA"}).json()
    assert len(lines) == 17_689
    assert len({(line["order_id"], line["line_number"]) for line in lines}) == 17_689
    pairs = [(line["order_id"], line["product_id"]) for line in lines]
    assert len(set(pairs)) < len(pairs), "the class data repeats products within an order"
    assert sum(line["quantity"] for line in lines) == 819_617


@db
@pytest.mark.parametrize("path", ["/orders", "/orders/lines"])
def test_unknown_scenario_is_a_404_with_the_field(client: TestClient, path: str):
    response = client.get(path, params={"scenario_id": "NOPE"})
    assert response.status_code == 404
    assert response.json() == {"detail": {"message": "Unknown scenario NOPE", "field": "scenario_id"}}


@db
def test_scenario_id_is_required(client: TestClient):
    assert client.get("/orders").status_code == 422
