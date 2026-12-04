"""Row-by-row validation of imported rows (RF-04, ERR-01 to ERR-03), the same rules as the import screen
(frontend/src/features/data-import/validation.ts).

The body of an import is the file's rows as JSON, in file order. Every error names the row of the file (the
header is row 1, so the first data row is 2), the field and a code: missing_column, empty, invalid_number,
not_positive, invalid_date, duplicate or unknown_id. Order line errors name their field as
"order_lines.<field>", with the rows of the lines file. The API imports nothing when any row has an error.

Order lines are identified by their order and line number, never by their product (REQ-01, AC-04): the same
product may appear on several lines of an order. The lines file may carry a line_number column; without it,
the lines of each order are numbered in file order.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from fastapi import HTTPException

from app.api.schemas import RowError

FIRST_DATA_ROW = 2
MAX_ID = 20  # identifiers are VARCHAR(20) in the database
MAX_NAME = 150

COLUMNS = {
    "products": ["product_id", "name", "sale_price", "manufacturing_days", "shelf_life_days"],
    "destinations": ["destination_id", "name", "latitude", "longitude"],
    "orders": ["order_id", "order_date", "customer_id", "destination_id"],
    "order_lines": ["order_id", "product_id", "quantity"],
}


def row_errors(rows: Rows) -> list[RowError]:
    """The errors as the response model; a value is only set when the error has one (it is optional)."""
    return [RowError.model_validate(error) for error in rows.errors]


@dataclass
class Rows:
    """Rows that passed, and the errors of the ones that did not."""

    valid: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)


class _Reader:
    """Reads one row's fields, recording an error for each invalid one."""

    def __init__(self, raw: dict[str, Any], row: int, errors: list[dict[str, Any]], prefix: str) -> None:
        self.raw, self.row, self.errors, self.prefix = raw, row, errors, prefix

    def error(self, name: str, code: str, value: Any = None) -> None:
        entry: dict[str, Any] = {"row": self.row, "field": self.prefix + name, "code": code}
        if value is not None:
            entry["value"] = str(value)
        self.errors.append(entry)

    def text(self, name: str, limit: int | None = None) -> str:
        value = self.raw.get(name)
        value = "" if value is None else str(value).strip()
        if not value:
            self.error(name, "empty")
        elif limit and len(value) > limit:
            raise HTTPException(status_code=422, detail={
                "message": f"Row {self.row}: {name} is longer than {limit} characters", "field": self.prefix + name})
        return value

    def number(self, name: str, *, integer: bool = False, positive: bool = False, non_negative: bool = False,
               low: float | None = None, high: float | None = None) -> float | None:
        raw = self.raw.get(name)
        if isinstance(raw, str):
            raw = raw.strip()
        if raw is None or raw == "":
            self.error(name, "empty")
            return None
        try:
            if isinstance(raw, bool):
                raise ValueError
            n = float(raw)
        except (TypeError, ValueError):
            self.error(name, "invalid_number", raw)
            return None
        if not math.isfinite(n) or (integer and not n.is_integer()) or (low is not None and n < low) or (
            high is not None and n > high
        ):
            self.error(name, "invalid_number", raw)
            return None
        if (positive and n <= 0) or (non_negative and n < 0):
            self.error(name, "not_positive", raw)
            return None
        return int(n) if integer else n

    def date(self, name: str) -> date | None:
        value = self.text(name)
        if not value:
            return None
        try:
            if len(value) != 10:
                raise ValueError
            return date.fromisoformat(value)
        except ValueError:
            self.error(name, "invalid_date", value)
            return None


def _check(kind: str, raws: list[dict[str, Any]], parse: Callable[[_Reader], dict[str, Any]],
           key: Callable[[dict[str, Any]], str], prefix: str = "", key_field: str | None = None) -> Rows:
    result = Rows()
    present = set().union(*(raw.keys() for raw in raws)) if raws else set(COLUMNS[kind])
    missing = [c for c in COLUMNS[kind] if c not in present]
    if missing:
        result.errors = [{"row": 1, "field": prefix + c, "code": "missing_column"} for c in missing]
        return result
    seen: set[str] = set()
    for index, raw in enumerate(raws):
        row = index + FIRST_DATA_ROW
        before = len(result.errors)
        reader = _Reader(raw if isinstance(raw, dict) else {}, row, result.errors, prefix)
        item = parse(reader)
        k = key(item)
        if k and k in seen:
            reader.error(key_field or COLUMNS[kind][0], "duplicate", k)
        seen.add(k)
        if len(result.errors) == before:
            item["_row"] = row
            result.valid.append(item)
    return result


def products(raws: list[dict[str, Any]]) -> Rows:
    return _check("products", raws, lambda r: {
        "product_id": r.text("product_id", MAX_ID),
        "name": r.text("name", MAX_NAME),
        "sale_price": r.number("sale_price", non_negative=True, high=99_999_999.99),
        "manufacturing_days": r.number("manufacturing_days", integer=True, non_negative=True, high=2_147_483_647),
        "shelf_life_days": r.number("shelf_life_days", integer=True, positive=True, high=2_147_483_647),
    }, lambda p: p["product_id"])


def destinations(raws: list[dict[str, Any]]) -> Rows:
    def parse(r: _Reader) -> dict[str, Any]:
        km = r.raw.get("km_from_mataro")
        return {
            "destination_id": r.text("destination_id", MAX_ID),
            "name": r.text("name", 200),
            "latitude": r.number("latitude", low=-90, high=90),
            "longitude": r.number("longitude", low=-180, high=180),
            "km_from_mataro": r.number("km_from_mataro", non_negative=True, high=999_999_999.9)
            if km not in (None, "") else None,
        }

    return _check("destinations", raws, parse, lambda d: d["destination_id"])


def orders(raws: list[dict[str, Any]], destination_ids: set[str]) -> Rows:
    def parse(r: _Reader) -> dict[str, Any]:
        order = {
            "order_id": r.text("order_id", MAX_ID),
            "order_date": r.date("order_date"),
            "customer_id": r.text("customer_id", MAX_ID),
            "destination_id": r.text("destination_id", MAX_ID),
        }
        if order["destination_id"] and order["destination_id"] not in destination_ids:
            r.error("destination_id", "unknown_id", order["destination_id"])
        return order

    return _check("orders", raws, parse, lambda o: o["order_id"])


def order_lines(raws: list[dict[str, Any]], order_ids: set[str], product_ids: set[str]) -> Rows:
    numbered = any(isinstance(raw, dict) and "line_number" in raw for raw in raws)

    def parse(r: _Reader) -> dict[str, Any]:
        line = {
            "order_id": r.text("order_id", MAX_ID),
            "product_id": r.text("product_id", MAX_ID),
            "quantity": r.number("quantity", integer=True, positive=True, high=2_147_483_647),
        }
        if numbered:
            line["line_number"] = r.number("line_number", integer=True, positive=True, high=32_767)
        if line["order_id"] and line["order_id"] not in order_ids:
            r.error("order_id", "unknown_id", line["order_id"])
        if line["product_id"] and line["product_id"] not in product_ids:
            r.error("product_id", "unknown_id", line["product_id"])
        return line

    # A line is its order and line number; with no line_number column, the file order numbers the lines, so
    # no two lines can clash. A repeated product is never a duplicate (AC-04).
    return _check("order_lines", raws, parse,
                  lambda l: f"{l['order_id']}|{l['line_number']}" if numbered and l["order_id"] and l.get("line_number")
                  else "",
                  prefix="order_lines.", key_field="line_number")
