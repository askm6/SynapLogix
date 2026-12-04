"""GET /fuel-prices: the fuel prices of Mataró, the depot where the trucks refuel (app/services/fuel_prices.py).

The interface shows them in its header and on Home, and every run takes its diesel price from here when it is
made. Read from the ministry's service at most every few minutes; when the service is unavailable, the last
reading is served with status "stale".
"""
from __future__ import annotations

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

from app.api.schemas import FuelPriceOut, FuelPrices
from app.services.fuel_prices import SOURCE, FuelReading, fuel_prices

router = APIRouter(tags=["fuel"])


def to_api(reading: FuelReading) -> FuelPrices:
    return FuelPrices(
        municipality=reading.municipality,
        status=reading.status,
        source=SOURCE,
        published_at=reading.source_time.isoformat(timespec="seconds") if reading.source_time else None,
        read_at=reading.read_at.isoformat(timespec="seconds") if reading.read_at else None,
        stations=reading.stations,
        diesel_eur_l=reading.diesel,
        fuels=[FuelPriceOut(code=f.code, name=f.name, average=f.average, min=f.minimum, max=f.maximum,
                            stations=f.stations) for f in reading.fuels],
    )


@router.get("/fuel-prices", response_model=FuelPrices)
async def get_fuel_prices() -> FuelPrices:
    """The fuel prices of Mataró now: live, the last saved reading if the ministry's service is down, or the
    reference diesel price if it has never been read."""
    return to_api(await run_in_threadpool(fuel_prices.current))
