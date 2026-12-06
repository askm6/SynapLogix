"""Distance-provider contracts and solver integration."""

from datetime import date

import pytest
from app.optim.distances import (
    FixedMatrixProvider,
    HaversineProvider,
    HaversineSource,
)
from app.optim.runs import Problem, solve
from synaplogix.data import DEPOT
from synaplogix.models import (
    Destination,
    Fleet,
    Order,
    OrderLine,
    Product,
)
from synaplogix.routing import distance_matrix


@pytest.fixture
def destinations():
    return {
        DEPOT: Destination(DEPOT, "Depot", 41.5381, 2.4447),
        "A": Destination("A", "Customer", 41.4, 2.1),
    }


@pytest.fixture
def matrix():
    return {
        (DEPOT, DEPOT): 0.0,
        (DEPOT, "A"): 10.0,
        ("A", DEPOT): 15.0,
        ("A", "A"): 0.0,
    }


@pytest.mark.parametrize("factor", [1.0, 1.25, 1.5])
def test_haversine_preserves_existing_calculation(destinations, factor):
    actual = HaversineProvider(factor).build(destinations)

    assert actual == distance_matrix(destinations, factor=factor)
    assert HaversineProvider(factor).describe(actual) == HaversineSource(
        provider="haversine", factor=factor
    )
    assert actual[DEPOT, DEPOT] == 0
    assert actual["A", "A"] == 0


@pytest.mark.parametrize("factor", [0, -1, float("nan"), float("inf")])
def test_haversine_rejects_invalid_factor(destinations, factor):
    with pytest.raises(ValueError, match="factor"):
        HaversineProvider(factor).build(destinations)


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (91, 0),
        (0, 181),
        (float("nan"), 0),
        (0, float("inf")),
    ],
)
def test_haversine_rejects_invalid_coordinates(latitude, longitude):
    places = {
        "A": Destination("A", "Invalid", latitude, longitude),
    }

    with pytest.raises(ValueError, match="Invalid"):
        HaversineProvider().build(places)


def test_fixed_matrix_preserves_direction_and_input(destinations, matrix):
    provider = FixedMatrixProvider(matrix)
    matrix[DEPOT, "A"] = 999

    actual = provider.build(destinations)

    assert actual[DEPOT, "A"] == 10
    assert actual["A", DEPOT] == 15

    actual[DEPOT, "A"] = 888
    assert provider.build(destinations)[DEPOT, "A"] == 10


def test_fixed_matrix_fingerprint_is_stable_and_specific(destinations, matrix):
    provider = FixedMatrixProvider(matrix)
    built = provider.build(destinations)
    source = provider.describe(built)
    reversed_destinations = dict(reversed(list(destinations.items())))

    reordered = provider.build(reversed_destinations)
    assert provider.describe(reordered) == source
    assert len(source.matrix_sha256) == 64

    built[DEPOT, "A"], built["A", DEPOT] = built["A", DEPOT], built[DEPOT, "A"]
    assert provider.describe(built).matrix_sha256 != source.matrix_sha256


def test_fixed_matrix_rejects_missing_connection(destinations, matrix):
    del matrix["A", DEPOT]

    with pytest.raises(ValueError, match="Missing distance"):
        FixedMatrixProvider(matrix).build(destinations)


def test_fixed_matrix_rejects_unknown_location(destinations, matrix):
    destinations["B"] = Destination("B", "Unknown", 40, 1)

    with pytest.raises(ValueError, match="Missing distance"):
        FixedMatrixProvider(matrix).build(destinations)


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf")])
def test_fixed_matrix_rejects_invalid_distance(destinations, matrix, value):
    matrix[DEPOT, "A"] = value

    with pytest.raises(ValueError, match="Invalid distance"):
        FixedMatrixProvider(matrix).build(destinations)


def test_fixed_matrix_rejects_nonzero_diagonal(destinations, matrix):
    matrix["A", "A"] = 1

    with pytest.raises(ValueError, match="Self-distance"):
        FixedMatrixProvider(matrix).build(destinations)


@pytest.mark.parametrize("provider_kind", ["fixed", "haversine"])
def test_providers_reject_identifier_mismatch(
    destinations, matrix, provider_kind
):
    destinations["A"] = Destination("B", "Mismatch", 41, 2)
    provider = (
        FixedMatrixProvider(matrix)
        if provider_kind == "fixed"
        else HaversineProvider()
    )

    with pytest.raises(ValueError, match="identifier mismatch"):
        provider.build(destinations)


def test_coordinate_changes_are_not_reused(destinations):
    provider = HaversineProvider()
    before = provider.build(destinations)

    destinations["A"] = Destination("A", "Moved", 40.4, -3.7)
    after = provider.build(destinations)

    assert before[DEPOT, "A"] != after[DEPOT, "A"]


def test_solver_and_validator_use_the_supplied_matrix(destinations, matrix):
    problem = Problem(
        orders=[
            Order(
                "O1",
                date(2026, 11, 1),
                "C1",
                "A",
                [OrderLine("P1", 10)],
            )
        ],
        products={
            "P1": Product("P1", "Product", 2.0, 1, 30),
        },
        destinations=destinations,
        fleet=Fleet(100, 50, 1.0),
    )

    solution = solve(
        problem,
        "clarke_wright",
        1,
        distance_provider=FixedMatrixProvider(matrix),
    )

    assert solution.distance_source.provider == "fixed_matrix"
    assert solution.routes == [["O1"]]
    assert solution.infeasible == {}
    assert solution.validation_errors == []

    feasible, kilometres, arrivals = solution.instance.evaluate(["O1"])

    assert feasible
    assert kilometres == 25
    assert len(arrivals) == 1
    assert solution.instance.dist[DEPOT, "A"] == 10
    assert solution.instance.dist["A", DEPOT] == 15
