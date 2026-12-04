"""Fleet configurations (GET /fleet, GET /fleet/current, POST /fleet) on the ConfiguracionesFlota table."""
from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.fleet import parse_fleet_id
from app.db.session import get_engine
from app.main import app
from tests.test_api import db

TEST_FLEET = {"fleet_id": "F001", "capacity_units": 60000, "speed_kmh": 70.0, "fuel_l_per_100km": 32.0,
              "max_driving_hours": None}
VALID = {"capacity_units": 12000, "speed_kmh": 80, "fuel_l_per_100km": 29.5, "max_driving_hours": 9}


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def restore_fleets() -> Iterator[None]:
    """Removes the configurations a test saves and resets the identity, so the next one is numbered as before."""
    with get_engine().begin() as connection:
        last = connection.execute(text("SELECT MAX(IdFlota) FROM ConfiguracionesFlota")).scalar_one()
    yield
    with get_engine().begin() as connection:
        connection.execute(text("DELETE FROM ConfiguracionesFlota WHERE IdFlota > :last"), {"last": last})
        connection.execute(text(f"DBCC CHECKIDENT ('ConfiguracionesFlota', RESEED, {int(last)})"))


def test_parse_fleet_id():
    assert parse_fleet_id("F001") == 1 and parse_fleet_id("F1234") == 1234
    assert parse_fleet_id("F") is None and parse_fleet_id("X001") is None and parse_fleet_id("F0a1") is None


@db
def test_the_test_fleet_is_the_first_configuration(client: TestClient):
    fleets = client.get("/fleet").json()
    assert fleets[-1] == TEST_FLEET
    ids = [int(f["fleet_id"][1:]) for f in fleets]
    assert ids == sorted(ids, reverse=True), "newest first"
    assert client.get("/fleet/current").json() == fleets[0]


@db
def test_saving_a_configuration_makes_it_current(client: TestClient, restore_fleets: None):
    before = client.get("/fleet").json()
    response = client.post("/fleet", json=VALID)
    assert response.status_code == 201
    saved = response.json()
    assert saved == {**VALID, "speed_kmh": 80.0, "max_driving_hours": 9.0, "fleet_id": saved["fleet_id"]}
    previous = parse_fleet_id(before[0]["fleet_id"])
    assert previous is not None and parse_fleet_id(saved["fleet_id"]) == previous + 1
    assert client.get("/fleet/current").json() == saved
    assert client.get("/fleet").json() == [saved, *before]
    # Without a driving limit
    unlimited = client.post("/fleet", json={**VALID, "max_driving_hours": None}).json()
    assert unlimited["max_driving_hours"] is None


@db
@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({**VALID, "capacity_units": 0}, "capacity_units"),
        ({**VALID, "capacity_units": 1.5}, "capacity_units"),
        ({**VALID, "speed_kmh": 0}, "speed_kmh"),
        ({**VALID, "fuel_l_per_100km": -1}, "fuel_l_per_100km"),
        ({**VALID, "fuel_l_per_100km": 150}, "fuel_l_per_100km"),
        ({**VALID, "cost_per_km": 1.1}, "cost_per_km"),
        ({**VALID, "max_driving_hours": 0}, "max_driving_hours"),
        ({k: v for k, v in VALID.items() if k != "speed_kmh"}, "speed_kmh"),
        ({**VALID, "fleet_id": "F999"}, "fleet_id"),
    ],
)
def test_invalid_configurations_are_rejected_in_the_contract_format(client: TestClient, body: dict, field: str):
    before = client.get("/fleet").json()
    response = client.post("/fleet", json=body)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["field"] == field and detail["message"].startswith(f"{field}: ")
    assert client.get("/fleet").json() == before, "nothing saved"
