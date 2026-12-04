"""Fuel prices of Mataró (app/services/fuel_prices.py, GET /fuel-prices), the Mataró clock and planning from now."""
from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.clock import MATARO, now_mataro, utc_offset_label
from app.core.config import Settings
from app.db.session import get_engine
from app.main import app
from app.services import fuel_prices as module
from app.services.fuel_prices import DIESEL, FuelPriceService, code_of, parse
from synaplogix.models import DEPARTURE_TIME, Order, OrderLine, Product, earliest_departure
from tests.test_api import db

# The shape of the ministry's answer (EstacionesTerrestres/FiltroMunicipio), with its comma decimals and the
# empty strings of the fuels a station does not sell.
MINISTRY = {
    "Fecha": "04/12/2026 12:10:05",
    "ResultadoConsulta": "OK",
    "ListaEESSPrecio": [
        {"Rótulo": "A", "Municipio": "Mataró", "Precio Gasoleo A": "1,459", "Precio Gasolina 95 E5": "1,529",
         "Precio Gasoleo Premium": "", "Precio Gases licuados del petróleo": "0,989"},
        {"Rótulo": "B", "Municipio": "Mataró", "Precio Gasoleo A": "1,419", "Precio Gasolina 95 E5": "1,489",
         "Precio Gasoleo Premium": "1,539", "Precio Gases licuados del petróleo": ""},
        {"Rótulo": "C", "Municipio": "Mataró", "Precio Gasoleo A": "1,439", "Precio Gasolina 95 E5": "",
         "Precio Gasoleo Premium": "", "Precio Gases licuados del petróleo": ""},
    ],
}
MUNICIPALITIES = [{"IDMunicipio": "1111", "Municipio": "Masnou, El"}, {"IDMunicipio": "1245", "Municipio": "Mataró"}]


def test_the_ministry_answer_is_averaged_per_fuel_with_diesel_first():
    reading = parse(MINISTRY, "Mataró", datetime(2026, 12, 4, 12, 15))
    assert reading.status == "live" and reading.stations == 3
    assert reading.source_time == datetime(2026, 12, 4, 12, 10, 5)
    diesel = reading.fuels[0]
    assert (diesel.code, diesel.name, diesel.stations) == (DIESEL, "Gasoleo A", 3)
    assert (diesel.average, diesel.minimum, diesel.maximum) == (1.439, 1.419, 1.459)
    assert reading.diesel == 1.439
    by_code = {f.code: f for f in reading.fuels}
    assert by_code["gasolina_95_e5"].average == 1.509 and by_code["gasolina_95_e5"].stations == 2
    assert by_code["gases_licuados_del_petroleo"].stations == 1
    assert code_of("Gases licuados del petróleo") == "gases_licuados_del_petroleo"


@pytest.fixture
def saved_readings() -> Iterator[None]:
    """Removes the readings a test saves."""
    with get_engine().connect() as connection:
        last = connection.execute(text("SELECT ISNULL(MAX(IdLectura), 0) FROM PreciosCombustible")).scalar_one()
    yield
    with get_engine().begin() as connection:
        connection.execute(text("DELETE FROM PreciosCombustible WHERE IdLectura > :last"), {"last": last})
        connection.execute(text(f"DBCC CHECKIDENT ('PreciosCombustible', RESEED, {int(last)}) WITH NO_INFOMSGS"))


class FakeMinistry:
    def __init__(self) -> None:
        self.down = False
        self.calls: list[str] = []

    def __call__(self, url: str) -> Any:
        self.calls.append(url)
        if self.down:
            raise OSError("HTTP Error 503: Service Unavailable")
        return MUNICIPALITIES if "MunicipiosPorProvincia" in url else MINISTRY


@db
def test_live_then_stale_then_reference(monkeypatch: pytest.MonkeyPatch, saved_readings: None):
    ministry = FakeMinistry()
    monkeypatch.setattr(module, "_get_json", ministry)
    settings = Settings(fuel_refresh_minutes=15, fuel_reference_diesel_eur_l=1.45)

    service = FuelPriceService(settings)
    live = service.current()
    assert live.status == "live" and live.diesel == 1.439
    assert ministry.calls[-1].endswith("/EstacionesTerrestres/FiltroMunicipio/1245"), "Mataró found by name"
    calls = len(ministry.calls)
    assert service.current() is live and len(ministry.calls) == calls, "cached for fuel_refresh_minutes"

    # The ministry goes down: a new process serves the last saved reading, and does not retry at once.
    ministry.down = True
    restarted = FuelPriceService(settings)
    stale = restarted.current()
    assert stale.status == "stale" and stale.diesel == 1.439 and stale.source_time == live.source_time
    calls = len(ministry.calls)
    assert restarted.current().status == "stale" and len(ministry.calls) == calls, "no retry within RETRY_AFTER"

    # Never read and nothing saved (here: the saved readings cannot be reached): the reference price.
    def no_database() -> None:
        raise RuntimeError("no database")

    monkeypatch.setattr(module, "get_engine", no_database)
    reference = FuelPriceService(settings).current()
    assert reference.status == "reference" and reference.diesel == 1.45 and reference.stations == 0


@db
def test_a_reading_is_saved_only_when_the_prices_change(monkeypatch: pytest.MonkeyPatch, saved_readings: None):
    # The ministry dates each answer with the time of the request: the same prices come with a new "Fecha".
    cheaper = json.loads(json.dumps(MINISTRY).replace('"1,459"', '"1,449"'))
    answers = [MINISTRY | {"Fecha": "04/12/2026 12:10:05"}, MINISTRY | {"Fecha": "04/12/2026 12:25:05"},
               cheaper | {"Fecha": "04/12/2026 12:40:05"}]

    def ministry(url: str) -> Any:
        return MUNICIPALITIES if "MunicipiosPorProvincia" in url else answers.pop(0)

    monkeypatch.setattr(module, "_get_json", ministry)
    service = FuelPriceService(Settings(fuel_refresh_minutes=0))  # every call reads the ministry
    query = "SELECT FechaFuente, FechaLectura, Precios FROM PreciosCombustible WHERE IdLectura > :last ORDER BY IdLectura"
    with get_engine().connect() as connection:
        last = connection.execute(text("SELECT ISNULL(MAX(IdLectura), 0) FROM PreciosCombustible")).scalar_one()
    first, same, changed = service.current(), service.current(), service.current()
    with get_engine().connect() as connection:
        rows = connection.execute(text(query), {"last": last}).all()
    assert len(rows) == 2, "the unchanged reading adds no row"
    assert rows[0].FechaFuente == datetime(2026, 12, 4, 12, 10, 5), "the first reading with these prices"
    # datetime2(0) rounds to the second.
    assert abs((rows[0].FechaLectura - same.read_at).total_seconds()) <= 1, "read again, unchanged"
    assert changed.diesel == 1.436 and rows[1].FechaFuente == datetime(2026, 12, 4, 12, 40, 5)
    assert first.diesel == same.diesel == 1.439


@db
def test_get_fuel_prices(monkeypatch: pytest.MonkeyPatch, saved_readings: None):
    monkeypatch.setattr(module, "_get_json", FakeMinistry())
    monkeypatch.setattr(module, "fuel_prices", FuelPriceService(Settings()))
    import app.api.fuel as fuel_api

    monkeypatch.setattr(fuel_api, "fuel_prices", module.fuel_prices)
    with TestClient(app) as client:
        body = client.get("/fuel-prices").json()
    assert body["status"] == "live" and body["municipality"] == "Mataró" and body["stations"] == 3
    assert body["diesel_eur_l"] == 1.439 and body["published_at"] == "2026-12-04T12:10:05"
    assert body["fuels"][0] == {"code": "gasoleo_a", "name": "Gasoleo A", "average": 1.439, "min": 1.419,
                                "max": 1.459, "stations": 3}
    assert "Ministerio" in body["source"] and json.dumps(body)


def test_the_mataro_clock_follows_summer_and_winter_time():
    assert utc_offset_label(datetime(2026, 1, 15, 12)) == "CET"
    assert utc_offset_label(datetime(2026, 7, 15, 12)) == "CEST"
    # Last Sunday of March 2026: 01:00 UTC is 03:00 in Mataró (02:00 -> 03:00); of October: 01:00 UTC is 02:00.
    assert datetime(2026, 3, 29, 1, 0, tzinfo=timezone.utc).astimezone(MATARO).hour == 3
    assert datetime(2026, 10, 25, 1, 0, tzinfo=timezone.utc).astimezone(MATARO).hour == 2
    expected = datetime.now(timezone.utc).astimezone(MATARO).replace(tzinfo=None)
    assert abs(now_mataro() - expected) < timedelta(seconds=2) and now_mataro().microsecond == 0


def test_no_truck_leaves_before_now():
    product = {"P": Product("P", "Yogur", 1.0, 1, 10)}
    order = Order("O", date(2026, 12, 1), "C", "D", [OrderLine("P", 5)])
    ready = datetime.combine(date(2026, 12, 3), DEPARTURE_TIME)  # order date + 1 + 1 day of manufacturing
    assert earliest_departure(order, product) == ready
    assert earliest_departure(order, product, datetime(2026, 12, 2, 9, 0)) == ready
    assert earliest_departure(order, product, datetime(2026, 12, 4, 12, 30)) == datetime(2026, 12, 4, 12, 30)


@db
def test_the_previous_address_of_the_service_is_tried_when_the_current_one_fails(
    monkeypatch: pytest.MonkeyPatch, saved_readings: None
):
    """The Ministry moved the service in December 2026; if an address stops answering, the other is used."""
    ministry = FakeMinistry()

    def only_the_old_address(url: str) -> Any:
        if url.startswith("https://new.example"):
            raise OSError("HTTP Error 503: Service Unavailable")
        return ministry(url)

    monkeypatch.setattr(module, "_get_json", only_the_old_address)
    settings = Settings(fuel_prices_url="https://new.example/api", fuel_prices_fallback_url="https://old.example/api")
    reading = FuelPriceService(settings).current()
    assert reading.status == "live" and reading.diesel == 1.439
    assert ministry.calls[-1].startswith("https://old.example/api/EstacionesTerrestres/FiltroMunicipio/")


def test_the_service_address_is_the_ministry_current_one():
    assert Settings(_env_file=None).fuel_prices_url.startswith("https://energia.serviciosmin.gob.es/")
