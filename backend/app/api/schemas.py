"""Response models of the API contract (frontend/README.md, frontend/src/services/api/schemas.ts).

Field names are the snake_case English of the contract; the values come from the Spanish class tables
(see app/api/catalog.py and docs/data/schema-mapping.md).
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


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


class OrderLine(BaseModel):
    order_id: str
    line_number: int = Field(gt=0, description="Identifies the line within its order; a product may repeat")
    product_id: str
    quantity: int = Field(gt=0)


class ErrorDetail(BaseModel):
    message: str
    field: str | None = None
