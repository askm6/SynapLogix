"""API and database setup.

Tests marked `db` run against the disposable SQL Server started by
scripts/test-backend-isolated.py. The unit tests run without that database.
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from urllib.parse import unquote_plus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import APP_TABLES, CLASS_TABLES, Destino, LineaPedido, Pedido, Producto
from app.db.session import get_engine, get_session
from app.main import app


def database_available() -> bool:
    if os.getenv("SYNAPLOGIX_TEST_SQL") != "1":
        return False
    try:
        with get_engine().connect() as connection:
            database = connection.execute(text("SELECT DB_NAME()")).scalar_one()
    except SQLAlchemyError as exc:
        raise pytest.UsageError("The isolated SQL test database is unavailable.") from exc
    if database != "SynapLogixTests":
        raise pytest.UsageError("SQL tests require the SynapLogixTests database.")
    return True


db = pytest.mark.skipif(
    not database_available(), reason="requires scripts/test-backend-isolated.py"
)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_connection_url_uses_odbc_and_keeps_the_password_out_of_repr():
    # Every field given, so variables of the environment (DB_HOST=db in the Docker image) do not change it.
    settings = Settings(_env_file=None, db_host="localhost", mssql_sa_password="S3cret!pw", db_name="BDIADelivery",
                        mssql_port=1433, db_user="sa", db_odbc_driver="ODBC Driver 18 for SQL Server", database_url=None)
    prefix = "mssql+pyodbc:///?odbc_connect="
    assert settings.sqlalchemy_url.startswith(prefix)
    url = unquote_plus(settings.sqlalchemy_url.removeprefix(prefix))
    assert "SERVER=localhost,1433;DATABASE=BDIADelivery;UID=sa;PWD=S3cret!pw" in url
    assert "TrustServerCertificate=yes" in url
    assert "S3cret" not in repr(settings)


def test_cors_allows_the_frontend(client: TestClient):
    response = client.options(
        "/health", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_health_reports_an_unreachable_database(client: TestClient):
    class Broken:
        def execute(self, *args: object, **kwargs: object) -> None:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    app.dependency_overrides[get_session] = lambda: Broken()
    body = client.get("/health").json()
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "unreachable"


@db
def test_health_with_the_class_database(client: TestClient):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["database"]["name"] == "SynapLogixTests"
    tables = body["database"]["tables"]
    assert set(tables) == set(CLASS_TABLES + APP_TABLES)
    assert all(tables[table] > 0 for table in CLASS_TABLES)
    assert all(tables[table] is not None and tables[table] >= 0 for table in APP_TABLES)


@db
def test_models_match_the_restored_schema():
    """Every mapped table and column exists in the database, and the class data keeps its rules."""
    with Session(get_engine()) as session:
        assert session.scalar(select(func.count()).select_from(Producto)) > 0
        assert session.scalar(select(func.count()).where(~LineaPedido.Cantidad.between(1, 500))) == 0
        pedido = session.scalars(select(Pedido).order_by(Pedido.IdPedido).limit(1)).one()
        assert pedido.lineas, "an order has its lines"
        assert all(linea.producto is not None for linea in pedido.lineas)
        destino = session.get(Destino, pedido.IdDestino)
        assert destino is not None and destino.Pais
        # Spanish destinations: every coordinate inside mainland Spain's bounding box.
        outside = session.scalar(
            select(func.count()).where(
                (Destino.Latitud < 35.9) | (Destino.Latitud > 43.9) | (Destino.Longitud < -9.4) | (Destino.Longitud > 3.4)
            )
        )
        assert outside == 0


@db
def test_the_database_is_the_complete_class_database():
    """Same rows per table as the class backup and MySQL dump (backend/scripts/verify_class_db.py checks more)."""
    from scripts.verify_class_db import EXPECTED_ROWS

    with get_engine().connect() as connection:
        for table, expected in EXPECTED_ROWS.items():
            assert connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one() == expected, table
