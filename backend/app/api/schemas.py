"""
Response models of the API contract (frontend/README.md,
frontend/src/services/api/schemas.ts).

Field names are the snake_case English of the contract; the values come from
the Spanish class tables (see app/api/catalog.py and
docs/data/schema-mapping.md).
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.optim.distances import DistanceProviderName, DistanceSource


class Product(BaseModel):
    product_id: str
    name: str
    sale_price: float = Field(ge=0)
    manufacturing_days: int = Field(ge=0)
    shelf_life_days: int = Field(gt=0)


class Destination(BaseModel):
    destination_id: str
    name: str
    latitude: float | None = Field(ge=-90, le=90)
    longitude: float | None = Field(ge=-180, le=180)
    km_from_mataro: float | None = Field(default=None, ge=0)


class ScenarioSummary(BaseModel):
    scenario_id: str
    name: str
    type: Literal["training", "real"]
    seed: int | None
    created_at: str
    n_orders: int = Field(ge=0)
    n_lines: int = Field(ge=0)
    total_units: int = Field(ge=0)


class Order(BaseModel):
    order_id: str
    scenario_id: str
    order_date: date
    customer_id: str
    destination_id: str


class OrderSummary(Order):
    """
    An order as GET /orders lists it, with its number of lines and units added
    up by the database (the lines themselves are at GET /orders/lines).
    """

    n_lines: int = Field(ge=0)
    units: int = Field(ge=0)


class OrderLine(BaseModel):
    order_id: str
    line_number: int = Field(
        gt=0,
        description=(
            "Identifies the line within its order; a product may repeat"
        ),
    )
    product_id: str
    quantity: int = Field(gt=0)


class ErrorDetail(BaseModel):
    message: str
    field: str | None = None


# optimization (CU-05)
Algorithm = Literal["clarke_wright", "ortools", "metaheuristic"]
RunStatus = Literal["queued", "running", "done", "failed"]
RunMessage = Literal["fallback_reference", "approximate_distances"]
InfeasibleReason = Literal["does_not_fit", "would_expire"]
ScenarioType = Literal["training", "real"]


class OptimizeRequest(BaseModel):
    """
    Body of POST /optimize. The time limit applies to the metaheuristic and
    OR-Tools (5 to 300 s on screen).
    """

    model_config = {"extra": "forbid"}

    scenario_id: str = Field(min_length=1)
    fleet_id: str = Field(min_length=1)
    algorithm: Algorithm
    time_limit_s: int = Field(ge=1, le=600)
    distance_provider: DistanceProviderName = "haversine"


Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class RoadRouteRequest(BaseModel):
    points: list[tuple[Latitude, Longitude]] = Field(min_length=2, max_length=50)


class RoadStep(BaseModel):
    geometry: str = Field(min_length=1)


class RoadLeg(BaseModel):
    distance: float = Field(ge=0, allow_inf_nan=False)
    steps: list[RoadStep] = Field(min_length=1)


class OptimizeResponse(BaseModel):
    run_id: str
    status: RunStatus


class Run(BaseModel):
    run_id: str
    scenario_id: str
    fleet_id: str
    algorithm: Algorithm
    n_trucks: int = Field(ge=0)
    total_km: float = Field(ge=0)
    total_cost: float = Field(ge=0)
    computation_time_s: float = Field(ge=0)
    created_at: str


class RouteDetail(BaseModel):
    """
    A truck's route; no `geometry` until OSRM is integrated (the map asks the
    public OSRM servers). Fuel and sales are empty for runs made before fuel
    costs (migration 0007).
    """

    route_id: str
    run_id: str
    truck_number: int = Field(gt=0)
    km: float = Field(ge=0)
    duration_h: float = Field(ge=0)
    units: int = Field(ge=0)
    load_factor: float = Field(ge=0, le=1)
    departure_at: str
    return_at: str
    fuel_litres: float | None = Field(ge=0)
    fuel_cost: float | None = Field(ge=0)
    revenue: float | None = Field(ge=0)


class Stop(BaseModel):
    route_id: str
    stop_order: int = Field(gt=0)
    destination_id: str
    order_id: str
    estimated_arrival: str
    expiry_margin_h: float


class InfeasibleOrder(BaseModel):
    order_id: str
    destination_id: str
    units: int
    reason: InfeasibleReason


FuelPriceStatus = Literal["live", "stale", "reference"]


class RunKpis(BaseModel):
    """
    Indicators of section 7.1 not already on the run row, and the run's fuel
    and money: total_cost of the run is its diesel cost, fuel_litres x
    fuel_price_eur_l. The fuel and money fields are empty (null) for runs made
    before fuel costs (migration 0007).
    """

    total_hours: float
    avg_load_factor: float
    avg_expiry_margin_h: float
    orders_served: int
    orders_infeasible: int
    lower_bound: int
    fuel_l_per_100km: float | None
    fuel_litres: float | None
    fuel_price_eur_l: float | None  # diesel in Mataró when the run was made
    fuel_price_status: FuelPriceStatus | None
    revenue: float | None  # sales of the orders served
    lost_revenue: float | None  # sales of the orders no truck can serve
    profit: float | None  # revenue - total_cost


class FleetSnapshot(BaseModel):
    fleet_id: str
    capacity_units: int
    speed_kmh: float
    fuel_l_per_100km: float
    max_driving_hours: float | None


class RunDetail(BaseModel):
    """
    GET /results/{run_id}. `message` is left out when there is none (the
    contract makes it optional).
    """

    run: Run
    status: RunStatus
    progress: float = Field(ge=0, le=1)
    message: RunMessage | None = None
    distance_source: DistanceSource | None = None
    scenario_name: str
    fleet: FleetSnapshot
    kpis: RunKpis | None
    routes: list[RouteDetail]
    stops: list[Stop]
    infeasible: list[InfeasibleOrder]
    validation_errors: list[str]
    error: str | None = None


# imports (RF-01 to 04)
class RowError(BaseModel):
    """
    An invalid value of an imported file: its row (the header is row 1), field
    and code.
    """

    row: int
    field: str
    code: Literal[
        "missing_column",
        "empty",
        "invalid_number",
        "not_positive",
        "invalid_date",
        "duplicate",
        "unknown_id",
    ]
    value: str | None = None


class ImportResult(BaseModel):
    dataset: Literal["products", "destinations", "orders", "order_lines"]
    imported: int = Field(ge=0)
    errors: list[RowError]


class OrdersImportResult(ImportResult):
    """
    POST /orders/import: the new scenario, or null when nothing was imported.
    """

    scenario: ScenarioSummary | None


# fuel prices of Mataró
class FuelPriceOut(BaseModel):
    code: (
        str  # gasoleo_a, gasolina_95_e5, ... (from the ministry's field name)
    )
    name: str  # as the ministry names it
    average: float  # EUR/L over the stations that sell it
    min: float
    max: float
    stations: int


class FuelPrices(BaseModel):
    """
    GET /fuel-prices: the fuel prices of Mataró, the depot where the trucks
    refuel.
    """

    municipality: str
    # live, stale (the service is unavailable: last saved reading) or reference
    status: FuelPriceStatus
    source: str
    published_at: str | None  # when the ministry published them (Mataró time)
    read_at: str | None  # when the API read them
    stations: int
    diesel_eur_l: (
        float  # Gasóleo A, the trucks' fuel: the price the next run uses
    )
    fuels: list[FuelPriceOut]
