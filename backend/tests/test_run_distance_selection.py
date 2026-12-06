"""Exercise provider selection through HTTP and the optimization worker."""

import json
import os
import time
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import DateTime, MetaData, Table, create_engine
from sqlalchemy.dialects.mssql import DATETIME2
from sqlalchemy.orm import Session

from app.api import optimize
from app.core.config import Settings
from app.db.models import (
    ConfiguracionFlota,
    Ejecucion,
    Escenario,
    Parada,
    PedidoInviable,
    Ruta,
)
from app.db.session import get_session
from app.main import app
from app.optim import runs
from app.optim.osrm_distances import OsrmMatrixError, request_local_table
from scripts.compare_road_distances import (
    ALGORITHMS,
    PUBLIC_ROAD_ACCESS,
    controlled_problem,
)
from synaplogix.data import DEPOT
from synaplogix.models import Destination, Order

DEPARTURE = datetime(2026, 11, 1, 8)


@pytest.fixture
def problem() -> runs.Problem:
    roads = json.loads(PUBLIC_ROAD_ACCESS.read_text(encoding="utf-8"))
    locations = {key: point["coordinates"] for key, point in roads.items()}
    problem = controlled_problem(locations)
    depot = problem.destinations[DEPOT]
    centres = list(problem.destinations.values())
    destinations = {DEPOT: depot}
    for i, centre in enumerate(centres):
        for j in range(1, 5):
            key = f"T{4 * i + j:02d}"
            # Distinct synthetic coordinates close to the mapped points.
            destinations[key] = Destination(
                key, key, centre.lat, centre.lon + j * 0.00015,
            )
    targets = list(destinations)[1:]
    problem.destinations = destinations
    problem.orders = [
        Order(
            f"TORD{i:03d}", DEPARTURE.date(), f"TC{i:03d}",
            targets[i % len(targets)], problem.orders[0].lines,
        )
        for i in range(60)
    ]
    problem.products["P1"] = replace(
        problem.products["P1"], shelf_life_days=4,
    )
    problem.fleet = replace(problem.fleet, capacity_units=150)
    problem.not_before = DEPARTURE
    return problem


@pytest.fixture
def client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problem: runs.Problem,
) -> Iterator[TestClient]:
    # Copy the application tables to an isolated database, substituting
    # SQLite equivalents for SQL Server date types and server-side clocks.
    engine = create_engine(f"sqlite:///{tmp_path / 'runs.db'}")
    metadata = MetaData()
    for model in (
        ConfiguracionFlota, Escenario, Ejecucion, Ruta, Parada, PedidoInviable,
    ):
        assert isinstance(model.__table__, Table)
        table = model.__table__.to_metadata(metadata)
        for column in table.columns:
            if isinstance(column.type, DATETIME2):
                column.type = DateTime()
            if column.name == "FechaCreacion":
                column.server_default = None
    metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            ConfiguracionFlota(
                IdFlota=1, CapacidadUnidades=problem.fleet.capacity_units,
                VelocidadKmh=50, ConsumoLitros100Km=25, HorasMaxConduccion=9,
                FechaCreacion=DEPARTURE,
            ),
            Escenario(
                IdEscenario="TEST", Nombre="Synthetic road integration",
                Tipo="training", Origen="imported", FechaCreacion=DEPARTURE,
                Semilla=problem.seed,
            ),
        ])
        session.commit()

    def session_override() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, session_override)
    monkeypatch.setattr(runs, "get_engine", lambda: engine)
    settings = Settings(
        osrm_port=5000, osrm_snap_limit_m=100,
        osrm_bounds=(1.90, 41.30, 3.00, 42.15),
    )
    monkeypatch.setattr(runs, "get_settings", lambda: settings)
    monkeypatch.setattr(runs.scenarios, "orders", lambda *_: [
        SimpleNamespace(
            order_id=order.id, order_date=order.order_date,
            customer_id=order.customer, destination_id=order.destination,
        )
        for order in problem.orders
    ])
    monkeypatch.setattr(runs.scenarios, "lines_by_order", lambda *_: {
        order.id: order.lines for order in problem.orders
    })
    monkeypatch.setattr(runs, "catalog_products", lambda _: [
        SimpleNamespace(
            product_id=product.id, name=product.name,
            sale_price=product.sale_price,
            manufacturing_days=product.manufacturing_days,
            shelf_life_days=product.shelf_life_days,
        )
        for product in problem.products.values()
    ])
    monkeypatch.setattr(runs, "catalog_destinations", lambda _: [
        SimpleNamespace(
            destination_id=point.id, name=point.name,
            latitude=point.lat, longitude=point.lon,
        )
        for point in problem.destinations.values()
    ])
    monkeypatch.setattr(optimize, "now_mataro", lambda: DEPARTURE)
    monkeypatch.setattr(
        runs, "fuel_prices", SimpleNamespace(
            current=lambda: SimpleNamespace(diesel=1.5, status="reference"),
        ),
    )
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        engine.dispose()
        (tmp_path / "runs.db").unlink(missing_ok=True)


def _run(client: TestClient, **overrides: str) -> dict[str, Any]:
    response = client.post("/optimize", json={
        "scenario_id": "TEST", "fleet_id": "F001",
        "algorithm": "clarke_wright", "time_limit_s": 1, **overrides,
    })
    assert response.status_code == 202, response.text
    run_id = response.json()["run_id"]
    until = time.monotonic() + 20
    while time.monotonic() < until:
        response = client.get(f"/results/{run_id}")
        assert response.status_code == 200, response.text
        detail = response.json()
        if detail["status"] in ("done", "failed"):
            return detail
        time.sleep(0.03)
    pytest.fail(f"{run_id} did not finish")


def _table(path: str) -> dict[str, Any]:
    coords = path.split("/")[4].split("?")[0].split(";")
    points = [
        {"location": [float(x) for x in point.split(",")], "distance": 0}
        for point in coords
    ]
    assert len(set(coords)) == len(coords) == 25
    return {
        "code": "Ok", "sources": points, "destinations": points,
        "data_version": "test-version",
        "distances": [
            [0 if i == j else 1500 + i * 7 + j for j in range(len(points))]
            for i in range(len(points))
        ],
    }


def _assert_done(detail: dict[str, Any], provider: str) -> None:
    assert detail["status"] == "done", detail
    assert detail["distance_source"]["provider"] == provider
    assert detail["kpis"]["orders_served"] == 60
    assert detail["infeasible"] == detail["validation_errors"] == []
    assert detail["run"]["total_km"] > 0
    assert detail["fleet"]["speed_kmh"] == 50
    assert detail["fleet"]["max_driving_hours"] == 9


def test_selection_and_existing_default(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def table(host: str, port: int, path: str, **options: Any) -> dict[str, Any]:
        calls.append(path)
        return _table(path)

    monkeypatch.setattr(runs, "request_osrm_table", table)
    for selection in ({}, {"distance_provider": "haversine"}):
        detail = _run(client, **selection)
        _assert_done(detail, "haversine")
        assert detail["message"] == "approximate_distances"
    assert calls == []

    detail = _run(client, distance_provider="osrm")
    _assert_done(detail, "osrm")
    source = detail["distance_source"]
    assert source["profile"] == "car"
    assert source["data_origin"] == "local_osrm"
    assert source["data_version"] == "test-version"
    assert source["snap_limit_m"] == 100
    assert len(source["matrix_sha256"]) == 64
    assert detail.get("message") != "approximate_distances"
    assert len(calls) == 1


def test_unknown_provider_is_rejected(client: TestClient) -> None:
    response = client.post("/optimize", json={
        "scenario_id": "TEST", "fleet_id": "F001", "time_limit_s": 1,
        "algorithm": "clarke_wright", "distance_provider": "unknown",
    })
    assert response.status_code == 422
    assert response.json()["detail"]["field"] == "distance_provider"


@pytest.mark.parametrize(
    ("failure", "message", "calls_expected"),
    [
        ("unreachable", "OSRM request failed", 1),
        ("connection", "Road connection unavailable", 1),
        ("snap", "limit 100 m", 1),
        ("coverage", "outside the configured OSRM map coverage", 0),
        ("size", "at most 25 points", 0),
    ],
)
def test_failed_osrm_runs_do_not_switch_provider(
    client: TestClient, problem: runs.Problem,
    monkeypatch: pytest.MonkeyPatch, failure: str, message: str,
    calls_expected: int,
) -> None:
    if failure == "coverage":
        problem.destinations["T01"] = Destination("T01", "Out", 40, -3)
    if failure == "size":
        problem.destinations["EXTRA"] = Destination("EXTRA", "Out", 42, 2.5)
        problem.orders[0] = replace(problem.orders[0], destination="EXTRA")
    calls: list[str] = []

    def table(host: str, port: int, path: str, **options: Any) -> dict[str, Any]:
        calls.append(path)
        if failure == "unreachable":
            raise OsrmMatrixError("Local OSRM request failed or timed out")
        payload = _table(path)
        if failure == "connection":
            payload["distances"][0][1] = None
        if failure == "snap":
            payload["sources"][0]["distance"] = 101
        return payload

    monkeypatch.setattr(runs, "request_osrm_table", table)
    detail = _run(client, distance_provider="osrm")
    assert detail["status"] == "failed"
    assert message in detail["error"]
    assert detail.get("distance_source") is None
    assert detail["routes"] == []
    assert len(calls) == calls_expected


@pytest.mark.skipif(
    os.getenv("SYNAPLOGIX_TEST_LOCAL_OSRM") != "1",
    reason="requires the local 25-point OSRM graph",
)
def test_all_algorithms_with_real_25_point_table(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    tables: list[dict[str, Any]] = []

    def table(host: str, port: int, path: str, **options: Any) -> object:
        payload = request_local_table(port, path)
        assert isinstance(payload, dict)
        tables.append(payload)
        return payload

    monkeypatch.setattr(runs, "request_osrm_table", table)
    fingerprints = set()
    for algorithm in ALGORITHMS:
        for provider in ("haversine", "osrm"):
            detail = _run(client, algorithm=algorithm,
                          distance_provider=provider)
            _assert_done(detail, provider)
            if provider == "osrm":
                source = detail["distance_source"]
                assert source["max_displacement_m"] <= 100
                fingerprints.add(source["matrix_sha256"])
            print(
                algorithm, provider, detail["run"]["total_km"],
                detail["run"]["n_trucks"], detail["run"]["computation_time_s"],
                detail["kpis"]["avg_expiry_margin_h"],
                detail["distance_source"].get("max_displacement_m"),
            )
    assert len(fingerprints) == 1
    assert len(tables) == 3
    matrix = tables[0]["distances"]
    assert len(matrix) == 25 and all(len(row) == 25 for row in matrix)
    assert any(
        matrix[i][j] != matrix[j][i] for i in range(25) for j in range(i)
    )
