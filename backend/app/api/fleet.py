"""Fleet configurations (CU-04): GET /fleet, GET /fleet/current and POST /fleet.

Stored in the application table ConfiguracionesFlota (migration 0002). Identifiers follow the frontend's
format, "F" and three digits ("F001" is the test fleet of the report). Saving creates a new configuration,
which becomes the current one; earlier ones stay for the history and for the runs that used them.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ConfiguracionFlota
from app.db.session import get_session

router = APIRouter(prefix="/fleet", tags=["fleet"])
SessionDep = Annotated[Session, Depends(get_session)]


class FleetConfigIn(BaseModel):
    """Body of POST /fleet. Same rules as the Fleet screen (ERR-08)."""

    model_config = ConfigDict(extra="forbid")

    capacity_units: int = Field(gt=0, description="Products a truck carries")
    speed_kmh: float = Field(gt=0, le=99_999.99)
    cost_per_km: float = Field(gt=0, le=999_999.9999)
    max_driving_hours: float | None = Field(default=None, gt=0, le=999.99, description="Daily limit, or null")


class FleetConfig(FleetConfigIn):
    fleet_id: str


def fleet_id(id_: int) -> str:
    return f"F{id_:03d}"


def parse_fleet_id(value: str) -> int | None:
    """'F001' -> 1; None for anything that is not a fleet identifier."""
    return int(value[1:]) if len(value) > 1 and value[0] == "F" and value[1:].isdigit() else None


def to_api(row: ConfiguracionFlota) -> FleetConfig:
    return FleetConfig(
        fleet_id=fleet_id(row.IdFlota),
        capacity_units=row.CapacidadUnidades,
        speed_kmh=float(row.VelocidadKmh),
        cost_per_km=float(row.CostePorKm),
        max_driving_hours=float(row.HorasMaxConduccion) if row.HorasMaxConduccion is not None else None,
    )


@router.get("", response_model=list[FleetConfig])
def list_fleets(session: SessionDep) -> list[FleetConfig]:
    """Every saved configuration, newest first."""
    rows = session.execute(select(ConfiguracionFlota).order_by(ConfiguracionFlota.IdFlota.desc())).scalars()
    return [to_api(row) for row in rows]


@router.get("/current", response_model=FleetConfig)
def current_fleet(session: SessionDep) -> FleetConfig:
    """The configuration used by default for new optimizations: the most recent one."""
    row = session.execute(select(ConfiguracionFlota).order_by(ConfiguracionFlota.IdFlota.desc()).limit(1)).scalar()
    if row is None:
        raise HTTPException(status_code=404, detail={"message": "No fleet configuration saved yet", "field": None})
    return to_api(row)


@router.post("", response_model=FleetConfig, status_code=201)
def save_fleet(config: FleetConfigIn, session: SessionDep) -> FleetConfig:
    """Saves a new configuration and makes it the current one."""
    row = ConfiguracionFlota(
        CapacidadUnidades=config.capacity_units,
        VelocidadKmh=Decimal(str(config.speed_kmh)),
        CostePorKm=Decimal(str(config.cost_per_km)),
        HorasMaxConduccion=Decimal(str(config.max_driving_hours)) if config.max_driving_hours is not None else None,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return to_api(row)
