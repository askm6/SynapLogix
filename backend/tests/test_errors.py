"""Errors in the contract's format (section 5.6) when the database is down or something unexpected fails,
and a run on a destination without coordinates (AC-05)."""
from __future__ import annotations

import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.api.schemas import Destination
from app.db.session import get_engine, get_session
from app.main import app
from app.optim import runs
from tests.sequences import sequences_restored
from tests.test_api import db

ORIGIN = {"Origin": "http://localhost:5173"}


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_an_unreachable_database_answers_503_in_the_contract_format(client: TestClient):
    def down() -> Iterator[None]:
        raise OperationalError("SELECT 1", {}, Exception("Login timeout expired"))
        yield  # pragma: no cover

    app.dependency_overrides[get_session] = down
    response = client.get("/products", headers=ORIGIN)
    assert response.status_code == 503
    assert response.json() == {"detail": {
        "message": "The database is not available: check that SQL Server is running and BDIADelivery is restored",
        "field": None,
    }}
    assert response.headers["access-control-allow-origin"] == ORIGIN["Origin"]


@pytest.mark.parametrize(
    ("state", "message"),
    [
        ("42000", "[42000] Cannot open database \"BDIADelivery\" requested by the login. The login failed. (4060)"),
        ("28000", "[28000] Login failed for user 'sa'. (18456)"),
    ],
)
def test_a_database_not_restored_or_a_refused_login_is_unavailable_too(client: TestClient, state: str, message: str):
    """SQL Server reports these as ProgrammingError; for the interface they mean the same: not available."""
    def not_ready() -> Iterator[None]:
        raise ProgrammingError("SELECT 1", {}, Exception(state, message))
        yield  # pragma: no cover

    app.dependency_overrides[get_session] = not_ready
    response = client.get("/scenarios")
    assert response.status_code == 503 and response.json()["detail"]["field"] is None


def test_any_other_database_error_is_a_500(client: TestClient):
    def bug() -> Iterator[None]:
        raise ProgrammingError("SELECT nothing", {}, Exception("42S02", "[42S02] Invalid object name 'Nothing'. (208)"))
        yield  # pragma: no cover

    app.dependency_overrides[get_session] = bug
    response = client.get("/scenarios")
    assert response.status_code == 500
    assert response.json()["detail"]["message"] == "Database error (ProgrammingError); see the API log"


def test_an_unexpected_error_answers_500_with_cors_headers(client: TestClient):
    def broken() -> Iterator[None]:
        raise RuntimeError("boom")
        yield  # pragma: no cover

    app.dependency_overrides[get_session] = broken
    response = client.get("/fleet", headers=ORIGIN)
    assert response.status_code == 500
    assert response.json() == {"detail": {"message": "Unexpected error (RuntimeError); see the API log", "field": None}}
    assert response.headers["access-control-allow-origin"] == ORIGIN["Origin"], "the interface can read it"


@db
def test_a_destination_without_coordinates_fails_the_run_with_a_clear_reason(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    """AC-05: distances are not invented; the run says which destination lacks coordinates."""
    catalog = runs.catalog_destinations

    def without_coordinates(session):  # type: ignore[no-untyped-def]
        return [Destination(destination_id=d.destination_id, name=d.name, latitude=None, longitude=None)
                if d.destination_id == "354" else d for d in catalog(session)]

    monkeypatch.setattr(runs, "catalog_destinations", without_coordinates)
    with sequences_restored():
        with get_engine().connect() as connection:
            last_run = connection.execute(text("SELECT ISNULL(MAX(IdEjecucion), 0) FROM Ejecuciones")).scalar_one()
        try:
            run_id = client.post("/optimize", json={"scenario_id": "BDIA", "fleet_id": "F001",
                                                    "algorithm": "clarke_wright", "time_limit_s": 1}).json()["run_id"]
            while (detail := client.get(f"/results/{run_id}").json())["status"] not in ("done", "failed"):
                time.sleep(0.2)
            assert detail["status"] == "failed"
            assert "Destination 354" in detail["error"] and "no GPS coordinates" in detail["error"]
        finally:
            with get_engine().begin() as connection:
                connection.execute(text("DELETE FROM Ejecuciones WHERE IdEjecucion > :last"), {"last": last_run})
                connection.execute(text(f"DBCC CHECKIDENT ('Ejecuciones', RESEED, {int(last_run)}) WITH NO_INFOMSGS"))
