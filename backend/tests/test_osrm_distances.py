"""Offline contract and optimization checks for the OSRM experiment."""

import json
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import optimize
from app.main import app
from app.optim.distances import FixedMatrixProvider
from app.optim import osrm_distances
from app.optim.osrm_distances import OsrmMatrixError, prepare_osrm_provider
from app.optim.runs import Problem, solve
from scripts.compare_road_distances import FIXTURE, compare, controlled_problem
from synaplogix.data import DEPOT
from synaplogix.models import Destination


def test_map_requests_bounded_geometry_from_configured_osrm(monkeypatch):
    seen = []

    def request(host, port, path, **options):
        seen.append((host, port, path, options))
        return {
            "code": "Ok",
            "routes": [{"legs": [
                {"distance": 1000, "steps": [{"geometry": "abc"}]},
            ]}],
        }

    settings = optimize.get_settings().model_copy(
        update={"osrm_host": "osrm", "osrm_port": 5500},
    )
    monkeypatch.setattr(optimize, "get_settings", lambda: settings)
    monkeypatch.setattr(optimize, "request_osrm", request)
    client = TestClient(app)
    points = [[41.5381, 2.4447], [41.55, 2.45]]
    response = client.post("/map/osrm-route", json={"points": points})
    assert response.status_code == 200
    assert response.json()[0]["steps"] == [{"geometry": "abc"}]
    host, port, path, _ = seen[0]
    assert (host, port) == ("osrm", 5500)
    assert path.startswith("/route/v1/driving/2.4447000,41.5381000;")
    assert "geometries=polyline6" in path
    assert client.post("/map/osrm-route", json={
        "points": points * 26,
    }).status_code == 422
    assert len(seen) == 1

    monkeypatch.setattr(optimize, "request_osrm",
                        lambda *_, **__: {"code": "NoRoute"})
    assert client.post("/map/osrm-route", json={
        "points": points,
    }).status_code == 502


def test_262_point_table_preserves_directions_and_kilometres():
    points = {
        DEPOT: Destination(DEPOT, "Depot", 41.5381, 2.4447),
        **{
            f"T{i:03d}": Destination(
                f"T{i:03d}", "Synthetic point", 41.55 + i * 0.0001, 2.44,
            )
            for i in range(261)
        },
    }

    def table(path: str) -> object:
        coords = path.split("/")[4].split("?")[0].split(";")
        waypoints = [
            {"location": [float(x) for x in point.split(",")], "distance": 0}
            for point in coords
        ]
        assert len(set(coords)) == len(coords) == 262
        return {
            "code": "Ok", "sources": waypoints, "destinations": waypoints,
            "distances": [
                [0 if i == j else 1500 + i * 7 + j for j in range(262)]
                for i in range(262)
            ],
        }

    provider = prepare_osrm_provider(
        points, table, data_origin="fixture", max_locations=300,
    )
    matrix = provider.build(points)
    assert len(matrix) == 68_644
    assert matrix[DEPOT, "T000"] == 1.501
    assert matrix["T000", DEPOT] == 1.507


@pytest.fixture
def scenario() -> tuple[Problem, dict[str, Any]]:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return controlled_problem(fixture["locations"]), fixture["table"]


def test_prepares_one_ordered_matrix_for_all_algorithms(scenario):
    problem, payload = scenario
    requests = []

    def fixture_table(path):
        requests.append(path)
        return payload

    provider = prepare_osrm_provider(
        dict(reversed(list(problem.destinations.items()))), fixture_table,
        data_origin="fixture",
    )
    matrix = provider.build(problem.destinations)
    assert matrix[DEPOT, "E"] == 193
    assert matrix["E", DEPOT] == 69
    assert matrix[DEPOT, DEPOT] == 0
    matrix[DEPOT, "E"] = 0

    results = compare(problem, provider)
    assert len(requests) == 1
    assert requests[0].startswith("/table/v1/driving/2.4447000,41.5381000;")
    assert requests[0].endswith("?annotations=distance")
    assert "fallback_speed" not in requests[0]
    assert len(results) == 6
    geographic = [
        r for r in results if r["distance_source"]["provider"] == "haversine"
    ]
    road = [r for r in results if r["distance_source"]["provider"] == "osrm"]
    assert len(geographic) == len(road) == 3
    assert all(r["orders_served"] == 5 for r in geographic)
    assert all(r["orders_served"] == 4 for r in road)
    for result in results:
        stops = [stop for route in result["routes"] for stop in route["stops"]]
        assert len(stops) == result["orders_served"]
        assert all(stop["expiry_margin_hours"] >= 0 for stop in stops)
    assert all(r["orders_infeasible"] == {"O5": "would expire"} for r in road)
    sources = [r["distance_source"] for r in road]
    assert sources[0] == sources[1] == sources[2]
    assert sources[0]["profile"] == "car"
    assert sources[0]["data_origin"] == "fixture"
    assert sources[0]["max_displacement_m"] == pytest.approx(24, abs=0.1)


def test_rejects_changes_to_the_prepared_coordinates(scenario):
    problem, payload = scenario
    provider = prepare_osrm_provider(
        problem.destinations, lambda _: payload, data_origin="fixture",
    )
    changed = dict(problem.destinations)
    changed["A"] = replace(changed["A"], lat=40)
    with pytest.raises(OsrmMatrixError, match="Destinations changed"):
        provider.build(changed)


@pytest.mark.parametrize(
    ("field", "index", "value", "error"),
    [
        ("destinations", 2, {"distance": 101, "location": [0, 0]}, "100 m"),
        ("sources", 1, None, "No road access point"),
        ("sources", 1, {"distance": 0, "location": [2.4, 41.5]}, "100 m"),
        (
            "sources", 0, {"distance": True, "location": [2.4, 41.5]},
            "invalid snap",
        ),
        ("distances", 2, [0], "column count"),
    ],
)
def test_rejects_invalid_access_and_table_shape(
    scenario, field, index, value, error,
):
    problem, payload = scenario
    payload[field][index] = value
    with pytest.raises(OsrmMatrixError, match=error):
        prepare_osrm_provider(
            problem.destinations, lambda _: payload, data_origin="fixture",
        )


@pytest.mark.parametrize(
    ("row", "column", "value", "error"),
    [
        (0, 1, None, "Road connection unavailable: D000 -> A"),
        (0, 1, -3, "Invalid road distance"),
        (0, 1, float("nan"), "Invalid road distance"),
        (0, 1, True, "Invalid road distance"),
        (0, 0, 1, "Nonzero road self-distance"),
    ],
)
def test_rejects_invalid_road_distance(scenario, row, column, value, error):
    problem, payload = scenario
    payload["distances"][row][column] = value
    with pytest.raises(OsrmMatrixError, match=error):
        prepare_osrm_provider(
            problem.destinations, lambda _: payload, data_origin="fixture",
        )


@pytest.mark.parametrize(
    ("response", "error"),
    [
        ({"code": "NoSegment"}, "could not match a coordinate"),
        ({"code": "NoTable"}, "could not connect"),
        ({"code": "TooBig"}, "server table limit"),
        ([], "did not resolve"),
        (None, "did not resolve"),
    ],
)
def test_rejects_a_failed_osrm_response(scenario, response, error):
    problem, _ = scenario
    with pytest.raises(OsrmMatrixError, match=error):
        prepare_osrm_provider(
            problem.destinations, lambda _: response, data_origin="fixture",
        )


def test_does_not_accept_estimated_fallback_cells(scenario):
    problem, payload = scenario
    payload["fallback_speed_cells"] = [[0, 1]]
    with pytest.raises(OsrmMatrixError, match="fallback"):
        prepare_osrm_provider(
            problem.destinations, lambda _: payload, data_origin="fixture",
        )


def test_rejects_oversize_tables_before_requesting(scenario):
    problem, _ = scenario
    destinations = dict(problem.destinations)
    for i in range(7):
        name = f"X{i}"
        destinations[name] = Destination(name, name, 41.7, 2.2)

    def unexpected_request(_):
        pytest.fail("No request should be made for an oversized table")

    with pytest.raises(OsrmMatrixError, match="at most 12"):
        prepare_osrm_provider(
            destinations, unexpected_request, data_origin="fixture",
        )


def test_clarke_wright_checks_both_orientations(scenario):
    problem, _ = scenario
    destinations = {
        key: problem.destinations[key] for key in (DEPOT, "A", "B")
    }
    problem = replace(
        problem, orders=problem.orders[:2], destinations=destinations,
    )
    matrix = {
        (DEPOT, DEPOT): 0, (DEPOT, "A"): 30, (DEPOT, "B"): 10,
        ("A", DEPOT): 5, ("A", "A"): 0, ("A", "B"): 100,
        ("B", DEPOT): 90, ("B", "A"): 20, ("B", "B"): 0,
    }
    solution = solve(
        problem, "clarke_wright", 1,
        distance_provider=FixedMatrixProvider(matrix),
    )
    assert solution.routes == [["O2", "O1"]]
    assert solution.validation_errors == []
    feasible, km, arrivals = solution.instance.evaluate(solution.routes[0])
    assert feasible and km == 35
    assert (arrivals[-1] - problem.not_before).total_seconds() == 2160
    assert solution.instance.with_rest_breaks(9) == pytest.approx(20.75)


@pytest.mark.parametrize(
    ("response_status", "body", "error"),
    [
        (200, b'{"code": "Ok"}', None),
        (302, b"", "HTTP 302"),
        (200, b"not-json", "not valid JSON"),
        (None, b"", "timed out"),
    ],
)
def test_loopback_transport(monkeypatch, response_status, body, error):
    calls = []

    class LocalConnection:
        def __init__(self, host, port, *, timeout):
            assert (host, port, timeout) == ("127.0.0.1", 5001, 10)

        def request(self, method, path, *, headers):
            calls.append((method, path))
            assert headers["User-Agent"].startswith("SynapLogix")

        def getresponse(self):
            if response_status is None:
                raise TimeoutError
            return self

        @property
        def status(self):
            return response_status

        def read(self, size):
            assert size == osrm_distances.MAX_RESPONSE_BYTES + 1
            return body

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(osrm_distances.http.client, "HTTPConnection",
                        LocalConnection)
    path = "/table/v1/driving/2.1,41.1?annotations=distance"
    if error is None:
        assert osrm_distances.request_local_table(5001, path) == {"code": "Ok"}
    else:
        with pytest.raises(OsrmMatrixError, match=error):
            osrm_distances.request_local_table(5001, path)
    assert calls == [("GET", path), "closed"]
