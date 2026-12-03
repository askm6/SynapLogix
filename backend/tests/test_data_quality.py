"""Regression tests for source data quality checks."""

from pathlib import Path

import pytest
from synaplogix.data_quality import (
    inspect_coordinates,
    inspect_identifiers,
    inspect_product_times,
    inspect_quantities,
    inspect_references,
    summarize_order_lines,
)

FIXTURES = Path(__file__).parent / "fixtures" / "source_import"


@pytest.mark.parametrize(
    "case, expected_lines, expected_duplicates, expected_units",
    [
        ("repeated_product", 2, 0, 50),
        ("duplicate_line", 3, 1, 70),
    ],
)
def test_order_line_summary(
    case,
    expected_lines,
    expected_duplicates,
    expected_units,
):
    source = FIXTURES / case / "order_lines.csv"

    result = summarize_order_lines(source)

    assert result["order_lines"] == expected_lines
    assert result["duplicated_line_identifiers"] == expected_duplicates
    assert result["total_units"] == expected_units
    assert result["distinct_orders"] == 1
    assert result["repeated_order_product_pairs"] == 1


def test_summary_reports_empty_dataset():
    source = FIXTURES / "empty_dataset" / "order_lines.csv"

    with pytest.raises(
        ValueError,
        match="^Input dataset contains no order lines$",
    ):
        summarize_order_lines(source)


def test_invalid_quantities_are_reported():
    source = FIXTURES / "invalid_quantities" / "order_lines.csv"

    valid_count, findings = inspect_quantities(source)

    assert valid_count == 2
    assert [
        (finding["record_number"], finding["reason"])
        for finding in findings
    ] == [
        (3, "missing_quantity"),
        (4, "non_integer_quantity"),
        (5, "non_integer_quantity"),
        (6, "quantity_out_of_range"),
        (7, "quantity_out_of_range"),
    ]


def test_missing_identifiers_are_reported():
    source = FIXTURES / "missing_identifiers" / "order_lines.csv"

    findings = inspect_identifiers(source)

    assert [
        (
            finding["record_number"],
            finding["field"],
            finding["reason"],
        )
        for finding in findings
    ] == [
        (2, "IdPedido", "missing_identifier"),
        (3, "NumeroLinea", "missing_identifier"),
        (4, "IdProducto", "missing_identifier"),
        (5, "IdProducto", "missing_identifier"),
    ]


def test_valid_lines_have_no_identifier_or_quantity_findings():
    source = FIXTURES / "repeated_product" / "order_lines.csv"

    valid_count, findings = inspect_quantities(source)

    assert valid_count == 2
    assert findings == []
    assert inspect_identifiers(source) == []


def test_unknown_references_are_reported():
    folder = FIXTURES / "unknown_references"

    findings = inspect_references(
        folder / "order_lines.csv",
        folder / "orders.csv",
        folder / "products.csv",
    )

    assert [
        (
            finding["record_number"],
            finding["field"],
            finding["value"],
            finding["reason"],
        )
        for finding in findings
    ] == [
        (2, "IdPedido", "999", "unknown_order"),
        (3, "IdProducto", "99", "unknown_product"),
        (4, "IdPedido", "999", "unknown_order"),
        (4, "IdProducto", "99", "unknown_product"),
    ]


@pytest.mark.parametrize(
    "inspect, expected_message",
    [
        (
            inspect_quantities,
            "Missing required column: Cantidad",
        ),
        (
            inspect_identifiers,
            "Missing required columns: IdProducto",
        ),
        (
            summarize_order_lines,
            "Missing required columns: IdProducto, Cantidad",
        ),
    ],
)
def test_missing_columns_are_reported(inspect, expected_message):
    source = FIXTURES / "missing_columns" / "order_lines.csv"

    with pytest.raises(ValueError) as error:
        inspect(source)

    assert str(error.value) == expected_message


@pytest.mark.parametrize(
    "field, value, expected_reason",
    [
        ("latitude", "", "missing_coordinate"),
        ("longitude", "   ", "missing_coordinate"),
        ("latitude", None, "missing_coordinate"),
        ("longitude", "abc", "non_numeric_coordinate"),
        ("latitude", "nan", "non_finite_coordinate"),
        ("longitude", "inf", "non_finite_coordinate"),
        ("latitude", "-inf", "non_finite_coordinate"),
        ("latitude", "90.1", "coordinate_out_of_range"),
        ("latitude", "-90.1", "coordinate_out_of_range"),
        ("longitude", "180.1", "coordinate_out_of_range"),
        ("longitude", "-180.1", "coordinate_out_of_range"),
    ],
)
def test_invalid_coordinates_are_reported(field, value, expected_reason):
    destination = {
        "destination_id": "D001",
        "latitude": "41.5381",
        "longitude": "2.4447",
    }
    destination[field] = value
    original = destination.copy()

    findings = inspect_coordinates([destination])

    assert findings == [{
        "record_number": 1,
        "destination_id": "D001",
        "field": field,
        "value": value,
        "reason": expected_reason,
    }]
    assert destination == original


@pytest.mark.parametrize(
    "latitude, longitude",
    [
        ("41.5381", "2.4447"),
        ("90", "180"),
        ("-90", "-180"),
        ("0", "0"),
    ],
)
def test_coordinates_within_global_bounds_are_accepted(
    latitude,
    longitude,
):
    destination = {
        "destination_id": "D001",
        "latitude": latitude,
        "longitude": longitude,
    }

    assert inspect_coordinates([destination]) == []


def test_both_coordinate_errors_are_reported():
    destination = {
        "destination_id": "D001",
        "latitude": "",
        "longitude": "abc",
    }

    findings = inspect_coordinates([destination])

    assert [
        (finding["field"], finding["reason"])
        for finding in findings
    ] == [
        ("latitude", "missing_coordinate"),
        ("longitude", "non_numeric_coordinate"),
    ]
    assert {finding["record_number"] for finding in findings} == {1}


@pytest.mark.parametrize(
    "field, value, expected_reason",
    [
        ("TiempoFabricacionMedioDias", "", "missing_days"),
        ("CaducidadDias", "   ", "missing_days"),
        ("TiempoFabricacionMedioDias", "abc", "non_integer_days"),
        ("CaducidadDias", "2.5", "non_integer_days"),
        ("TiempoFabricacionMedioDias", "-1", "days_below_minimum"),
        ("CaducidadDias", "0", "days_below_minimum"),
        ("CaducidadDias", "-1", "days_below_minimum"),
    ],
)
def test_invalid_product_times_are_reported(
    tmp_path,
    field,
    value,
    expected_reason,
):
    row = {
        "IdProducto": "25",
        "TiempoFabricacionMedioDias": "0",
        "CaducidadDias": "1",
    }
    row[field] = value
    source = tmp_path / "products.csv"
    source.write_text(
        "IdProducto,TiempoFabricacionMedioDias,CaducidadDias\n"
        f"{row['IdProducto']},{row['TiempoFabricacionMedioDias']},"
        f"{row['CaducidadDias']}\n",
        encoding="utf-8",
    )
    original = source.read_bytes()

    findings = inspect_product_times(source)

    assert findings == [{
        "record_number": 1,
        "product_id": "25",
        "field": field,
        "value": value,
        "reason": expected_reason,
    }]
    assert source.read_bytes() == original


def test_minimum_valid_product_times_are_accepted(tmp_path):
    source = tmp_path / "products.csv"
    source.write_text(
        "IdProducto,TiempoFabricacionMedioDias,CaducidadDias\n"
        "25,0,1\n",
        encoding="utf-8",
    )

    assert inspect_product_times(source) == []


def test_product_times_require_expected_columns(tmp_path):
    source = tmp_path / "products.csv"
    source.write_text("IdProducto\n25\n", encoding="utf-8")

    with pytest.raises(ValueError) as error:
        inspect_product_times(source)

    assert str(error.value) == (
        "Missing required columns: "
        "TiempoFabricacionMedioDias, CaducidadDias"
    )
