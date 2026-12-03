"""Read-only quality checks for source datasets."""

import csv
import math
from collections import Counter


def summarize_order_lines(source):
    if not source.is_file():
        raise FileNotFoundError(f"Input file not found: {source}")

    required_fields = (
        "IdPedido",
        "NumeroLinea",
        "IdProducto",
        "Cantidad",
    )

    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        columns = reader.fieldnames or []

        missing_columns = [
            field for field in required_fields if field not in columns
        ]
        if missing_columns:
            raise ValueError(
                f"Missing required columns: {', '.join(missing_columns)}"
            )

        rows = list(reader)

    if not rows:
        raise ValueError("Input dataset contains no order lines")

    line_keys = Counter(
        (row["IdPedido"], row["NumeroLinea"]) for row in rows
    )
    product_pairs = Counter(
        (row["IdPedido"], row["IdProducto"]) for row in rows
    )

    return {
        "order_lines": len(rows),
        "distinct_orders": len({row["IdPedido"] for row in rows}),
        "duplicated_line_identifiers": sum(
            count > 1 for count in line_keys.values()
        ),
        "repeated_order_product_pairs": sum(
            count > 1 for count in product_pairs.values()
        ),
        "total_units": sum(int(row["Cantidad"]) for row in rows),
    }


def inspect_quantities(source):
    findings = []
    valid_count = 0

    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        if "Cantidad" not in (reader.fieldnames or []):
            raise ValueError("Missing required column: Cantidad")

        for record_number, row in enumerate(reader, start=1):
            raw_value = row.get("Cantidad")
            value = (raw_value or "").strip()

            if not value:
                reason = "missing_quantity"
            else:
                try:
                    quantity = int(value)
                except ValueError:
                    reason = "non_integer_quantity"
                else:
                    if 1 <= quantity <= 500:
                        valid_count += 1
                        continue
                    reason = "quantity_out_of_range"

            findings.append({
                "record_number": record_number,
                "order_id": row.get("IdPedido"),
                "line_number": row.get("NumeroLinea"),
                "field": "Cantidad",
                "value": raw_value,
                "reason": reason,
            })

    return valid_count, findings


def inspect_identifiers(source):
    required_fields = ("IdPedido", "NumeroLinea", "IdProducto")
    findings = []

    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        columns = reader.fieldnames or []

        missing_columns = [
            field for field in required_fields if field not in columns
        ]
        if missing_columns:
            raise ValueError(
                f"Missing required columns: {', '.join(missing_columns)}"
            )

        for record_number, row in enumerate(reader, start=1):
            for field in required_fields:
                raw_value = row.get(field)

                if raw_value is None or not raw_value.strip():
                    findings.append({
                        "record_number": record_number,
                        "field": field,
                        "value": raw_value,
                        "reason": "missing_identifier",
                    })

    return findings


def inspect_references(lines_source, orders_source, products_source):
    def read_records(source, required_fields):
        with source.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            columns = reader.fieldnames or []
            missing = [
                field for field in required_fields if field not in columns
            ]
            if missing:
                raise ValueError(
                    f"Missing required columns: {', '.join(missing)}"
                )
            return list(reader)

    orders = read_records(orders_source, ("IdPedido",))
    products = read_records(products_source, ("IdProducto",))
    lines = read_records(lines_source, ("IdPedido", "IdProducto"))

    order_ids = {
        row["IdPedido"] for row in orders
        if row["IdPedido"] and row["IdPedido"].strip()
    }
    product_ids = {
        row["IdProducto"] for row in products
        if row["IdProducto"] and row["IdProducto"].strip()
    }

    findings = []
    reference_checks = (
        ("IdPedido", order_ids, "unknown_order"),
        ("IdProducto", product_ids, "unknown_product"),
    )

    for record_number, row in enumerate(lines, start=1):
        for field, known_ids, reason in reference_checks:
            value = row.get(field)

            # Missing values are reported by inspect_identifiers.
            if value is None or not value.strip():
                continue

            if value not in known_ids:
                findings.append({
                    "record_number": record_number,
                    "field": field,
                    "value": value,
                    "reason": reason,
                })

    return findings


def inspect_coordinates(destinations):
    """Report invalid coordinates without modifying destination records."""
    findings = []

    for record_number, row in enumerate(destinations, start=1):
        for field, minimum, maximum in (
            ("latitude", -90, 90),
            ("longitude", -180, 180),
        ):
            raw_value = row.get(field)
            value = (raw_value or "").strip()

            if not value:
                reason = "missing_coordinate"
            else:
                try:
                    coordinate = float(value)
                except ValueError:
                    reason = "non_numeric_coordinate"
                else:
                    if not math.isfinite(coordinate):
                        reason = "non_finite_coordinate"
                    elif not minimum <= coordinate <= maximum:
                        reason = "coordinate_out_of_range"
                    else:
                        continue

            findings.append({
                "record_number": record_number,
                "destination_id": row.get("destination_id"),
                "field": field,
                "value": raw_value,
                "reason": reason,
            })

    return findings


def inspect_product_times(source):
    """Report invalid manufacturing and shelf-life values in days."""
    required_fields = (
        "IdProducto",
        "TiempoFabricacionMedioDias",
        "CaducidadDias",
    )
    findings = []

    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        columns = reader.fieldnames or []
        missing = [
            field for field in required_fields if field not in columns
        ]

        if missing:
            raise ValueError(
                f"Missing required columns: {', '.join(missing)}"
            )

        for record_number, row in enumerate(reader, start=1):
            for field, minimum in (
                ("TiempoFabricacionMedioDias", 0),
                ("CaducidadDias", 1),
            ):
                raw_value = row.get(field)
                value = (raw_value or "").strip()

                if not value:
                    reason = "missing_days"
                else:
                    try:
                        days = int(value)
                    except ValueError:
                        reason = "non_integer_days"
                    else:
                        if days >= minimum:
                            continue
                        reason = "days_below_minimum"

                findings.append({
                    "record_number": record_number,
                    "product_id": row.get("IdProducto"),
                    "field": field,
                    "value": raw_value,
                    "reason": reason,
                })

    return findings
