"""Fuel prices in Mataró, the depot where the trucks refuel (GET /fuel-prices and the cost of every run).

Source: the official REST service of Spain's Ministry for the Ecological Transition and the Demographic
Challenge (the data of the Geoportal de Gasolineras), which every station must keep up to date. It is free and
needs no key. The service lists the stations of a municipality with the price of each fuel; this module
averages each fuel over Mataró's stations. The trucks run on diesel ("Gasóleo A"), whose average price makes
the cost per km of the fleet: fuel_l_per_100km / 100 x price.

Readings are cached for fuel_refresh_minutes, and saved (PreciosCombustible) when the prices change: the
service dates each answer with the time of the request, so an unchanged reading only updates the time the
last saved prices were read. So:
- live: read from the service within the refresh interval;
- stale: the service could not be read (it is sometimes down for maintenance); the last saved reading is used,
  with its own time, and the service is tried again after RETRY_AFTER;
- reference: there has never been a reading; the reference diesel price of the settings is used.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import unicodedata
import urllib.request
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from statistics import mean
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import now_mataro
from app.core.config import Settings, get_settings
from app.db.models import PrecioCombustible
from app.db.session import get_engine

log = logging.getLogger(__name__)

SOURCE = "Ministerio para la Transición Ecológica y el Reto Demográfico (Geoportal de Gasolineras)"
DIESEL = "gasoleo_a"  # the trucks' fuel
TIMEOUT_S = 8
RETRY_AFTER = timedelta(minutes=2)
Status = Literal["live", "stale", "reference"]


@dataclass(frozen=True)
class FuelPrice:
    code: str  # gasoleo_a, gasolina_95_e5, ... (from the service's field name)
    name: str  # as the service names it: "Gasoleo A", "Gasolina 95 E5", ...
    average: float  # EUR/L over the stations that sell it
    minimum: float
    maximum: float
    stations: int


@dataclass(frozen=True)
class FuelReading:
    municipality: str
    status: Status
    source_time: datetime | None  # when the ministry published the prices (Mataró time)
    read_at: datetime | None  # when this API read them
    stations: int
    fuels: list[FuelPrice] = field(default_factory=list)

    @property
    def diesel(self) -> float:
        for fuel in self.fuels:
            if fuel.code == DIESEL:
                return fuel.average
        return get_settings().fuel_reference_diesel_eur_l


def code_of(name: str) -> str:
    """'Gasoleo A' -> 'gasoleo_a', 'Gases licuados del petróleo' -> 'gases_licuados_del_petroleo'."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")


def _price(text: str) -> float | None:
    text = (text or "").strip().replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value > 0 else None


def parse(payload: dict[str, Any], municipality: str, read_at: datetime) -> FuelReading:
    """A reading from the service's answer: every "Precio <fuel>" field of every station, averaged per fuel."""
    stations = payload.get("ListaEESSPrecio") or []
    prices: dict[str, tuple[str, list[float]]] = {}
    for station in stations:
        for key, value in station.items():
            if not key.startswith("Precio "):
                continue
            price = _price(value)
            if price is not None:
                name = key[len("Precio "):].strip()
                prices.setdefault(code_of(name), (name, []))[1].append(price)
    fuels = [
        FuelPrice(code, name, round(mean(values), 3), min(values), max(values), len(values))
        for code, (name, values) in prices.items()
    ]
    fuels.sort(key=lambda f: (f.code != DIESEL, f.name))
    try:
        source_time: datetime | None = datetime.strptime(str(payload.get("Fecha", "")), "%d/%m/%Y %H:%M:%S")
    except ValueError:
        source_time = None
    return FuelReading(municipality, "live", source_time, read_at, len(stations), fuels)


def _get_json(url: str) -> Any:
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "SynapLogix"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.loads(response.read().decode("utf-8"))


def _key(name: str) -> str:
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold().strip()


class FuelPriceService:
    """Thread-safe cache of the current reading. One instance per process (`fuel_prices`)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._reading: FuelReading | None = None
        self._failed_at: datetime | None = None
        self._municipality_id: str | None = None

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def current(self) -> FuelReading:
        """The current prices: a fresh reading, the cached one, or the last saved one."""
        with self._lock:
            now = now_mataro()
            reading = self._reading
            refresh = timedelta(minutes=self.settings.fuel_refresh_minutes)
            if reading is not None and reading.status == "live" and reading.read_at and now - reading.read_at < refresh:
                return reading
            if self._failed_at is None or now - self._failed_at >= RETRY_AFTER:
                try:
                    reading = self._fetch(now)
                    self._save(reading)
                    self._reading, self._failed_at = reading, None
                    return reading
                except Exception as error:  # noqa: BLE001 - any failure of the service falls back to saved prices
                    log.warning("Fuel prices of %s could not be read: %s", self.settings.fuel_municipality, error)
                    self._failed_at = now
            return self._fallback()

    def _fetch(self, now: datetime) -> FuelReading:
        """Reads the service at its address, or at its previous one if that fails."""
        settings = self.settings
        bases = [settings.fuel_prices_url, settings.fuel_prices_fallback_url]
        errors: list[str] = []
        for base in (b.rstrip("/") for b in bases if b):
            try:
                return self._fetch_from(base, now)
            except Exception as error:  # noqa: BLE001 - try the next address, report them all
                errors.append(f"{base}: {error}")
        raise RuntimeError("; ".join(errors))

    def _fetch_from(self, base: str, now: datetime) -> FuelReading:
        settings = self.settings
        if self._municipality_id is None:
            self._municipality_id = settings.fuel_municipality_id or self._find_municipality(base)
        payload = _get_json(f"{base}/EstacionesTerrestres/FiltroMunicipio/{self._municipality_id}")
        if str(payload.get("ResultadoConsulta", "OK")).upper() != "OK":
            raise RuntimeError(f"the service answered {payload.get('ResultadoConsulta')!r}")
        reading = parse(payload, settings.fuel_municipality, now)
        if not reading.fuels:
            raise RuntimeError("the service listed no prices")
        return reading

    def _find_municipality(self, base: str) -> str:
        wanted = _key(self.settings.fuel_municipality)
        for item in _get_json(f"{base}/Listados/MunicipiosPorProvincia/{self.settings.fuel_province_id}"):
            if _key(str(item.get("Municipio", ""))) == wanted:
                return str(item["IDMunicipio"])
        raise RuntimeError(f"{self.settings.fuel_municipality} is not in province {self.settings.fuel_province_id}")

    def _save(self, reading: FuelReading) -> None:
        """Keeps every change of the prices, for outages and history: a new row when they differ from the last
        saved ones; otherwise only the time that row was last read (migration 0009)."""
        try:
            prices = json.dumps([asdict(f) for f in reading.fuels], ensure_ascii=False)
            read_at = reading.read_at or now_mataro()
            with Session(get_engine()) as session:
                last = session.scalars(
                    select(PrecioCombustible).order_by(PrecioCombustible.IdLectura.desc()).limit(1)
                ).first()
                if last is not None and (last.Municipio, last.NumEstaciones, last.Precios) == (
                    reading.municipality, reading.stations, prices
                ):
                    last.FechaLectura = read_at
                else:
                    session.add(PrecioCombustible(
                        Municipio=reading.municipality, FechaFuente=reading.source_time, FechaLectura=read_at,
                        NumEstaciones=reading.stations, Precios=prices,
                    ))
                session.commit()
        except Exception as error:  # noqa: BLE001 - prices are still served when they cannot be saved
            log.warning("Fuel prices could not be saved: %s", error)

    def _fallback(self) -> FuelReading:
        if self._reading is not None:
            return replace(self._reading, status="stale")
        try:
            with Session(get_engine()) as session:
                last = session.scalars(
                    select(PrecioCombustible).order_by(PrecioCombustible.IdLectura.desc()).limit(1)
                ).first()
            if last is not None:
                fuels = [FuelPrice(**item) for item in json.loads(last.Precios)]
                self._reading = FuelReading(last.Municipio, "stale", last.FechaFuente, last.FechaLectura,
                                            last.NumEstaciones, fuels)
                return self._reading
        except Exception as error:  # noqa: BLE001 - without the database, the reference price still works
            log.warning("Saved fuel prices could not be read: %s", error)
        diesel = self.settings.fuel_reference_diesel_eur_l
        return FuelReading(self.settings.fuel_municipality, "reference", None, None, 0,
                           [FuelPrice(DIESEL, "Gasoleo A", diesel, diesel, diesel, 0)])


fuel_prices = FuelPriceService()
