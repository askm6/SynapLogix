"""Bounded car-profile distance matrices from a configured OSRM service."""

import http.client
import json
import math
from collections.abc import Callable
from typing import Literal, TypeGuard

from synaplogix.data import DEPOT
from synaplogix.models import Destination
from synaplogix.routing import haversine_km

from app.optim.distances import (
    DistanceMatrix,
    FixedMatrixProvider,
    OsrmSource,
    matrix_fingerprint,
)

MAX_LOCATIONS = 12  # Comparison command, including the depot.
SNAP_LIMIT_M = 100.0
TIMEOUT_S = 10
MAX_RESPONSE_BYTES = 256 * 1024
TableRequest = Callable[[str], object]
DataOrigin = Literal["fixture", "local_osrm"]
Bounds = tuple[float, float, float, float]


class OsrmMatrixError(ValueError):
    """The experiment cannot use the returned road matrix."""


def request_local_table(port: int, path: str) -> object:
    """Keep the original comparison command on loopback."""
    return request_osrm_table("127.0.0.1", port, path)


def request_osrm_table(
    host: str,
    port: int,
    path: str,
    *,
    timeout: float = TIMEOUT_S,
    max_response_bytes: int = MAX_RESPONSE_BYTES,
) -> object:
    """Contact the configured OSRM service without following redirects."""
    connection = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request(
            "GET", path, headers={"User-Agent": "SynapLogix-Experiment/1.0"},
        )
        response = connection.getresponse()
        body = response.read(max_response_bytes + 1)
        if len(body) > max_response_bytes:
            raise OsrmMatrixError("OSRM table exceeds the response size limit")
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeError) as error:
            raise OsrmMatrixError(
                f"OSRM table is not valid JSON (HTTP {response.status})"
            ) from error
        if response.status == 200:
            return payload
        if isinstance(payload, dict) and payload.get("code") in (
            "NoSegment", "NoTable", "TooBig",
        ):
            return payload
        raise OsrmMatrixError(f"Local OSRM returned HTTP {response.status}")
    except (OSError, http.client.HTTPException) as error:
        raise OsrmMatrixError(
            "Local OSRM request failed or timed out"
        ) from error
    finally:
        connection.close()


class PreparedOsrmProvider:
    """A single validated matrix shared by all runs of the experiment."""

    def __init__(
        self,
        destinations: dict[str, Destination],
        matrix: DistanceMatrix,
        data_origin: DataOrigin,
        data_version: str | None,
        max_displacement_m: float,
        snap_limit_m: float,
    ) -> None:
        self._destinations = destinations.copy()
        self._matrix = FixedMatrixProvider(matrix)
        self._data_origin = data_origin
        self._data_version = data_version
        self._max_displacement_m = max_displacement_m
        self._snap_limit_m = snap_limit_m

    def build(self, destinations: dict[str, Destination]) -> DistanceMatrix:
        if destinations != self._destinations:
            raise OsrmMatrixError(
                "Destinations changed after preparing the table"
            )
        return self._matrix.build(destinations)

    def describe(self, distances: DistanceMatrix) -> OsrmSource:
        return OsrmSource(
            provider="osrm",
            profile="car",
            data_origin=self._data_origin,
            matrix_sha256=matrix_fingerprint(distances),
            snap_limit_m=self._snap_limit_m,
            max_displacement_m=self._max_displacement_m,
            data_version=self._data_version,
        )


def prepare_osrm_provider(
    destinations: dict[str, Destination],
    request_table: TableRequest,
    *,
    data_origin: DataOrigin,
    max_locations: int = MAX_LOCATIONS,
    snap_limit_m: float = SNAP_LIMIT_M,
    bounds: Bounds | None = None,
) -> PreparedOsrmProvider:
    """Request and validate one directed table before any solver starts."""
    if DEPOT not in destinations or len(destinations) > max_locations:
        raise OsrmMatrixError(
            f"OSRM needs the depot and at most {max_locations} points "
            f"(received {len(destinations)}, including the depot if present)"
        )
    points = [destinations[DEPOT]]
    points.extend(
        destinations[key] for key in sorted(destinations) if key != DEPOT
    )
    for key, point in destinations.items():
        if (
            point.id != key
            or not math.isfinite(point.lat)
            or not math.isfinite(point.lon)
            or not -90 <= point.lat <= 90
            or not -180 <= point.lon <= 180
        ):
            raise OsrmMatrixError(f"Invalid coordinate or identifier: {key}")
        if bounds is not None:
            west, south, east, north = bounds
            if not (west <= point.lon <= east and south <= point.lat <= north):
                raise OsrmMatrixError(
                    f"Destination {key} is outside the configured OSRM "
                    "map coverage"
                )
    coordinates = ";".join(f"{p.lon:.7f},{p.lat:.7f}" for p in points)
    path = f"/table/v1/driving/{coordinates}?annotations=distance"
    payload = request_table(path)
    if not isinstance(payload, dict):
        raise OsrmMatrixError("OSRM did not resolve the table")
    code = payload.get("code")
    if code == "NoSegment":
        raise OsrmMatrixError("OSRM could not match a coordinate to a road")
    if code == "NoTable":
        raise OsrmMatrixError("OSRM could not connect the requested points")
    if code == "TooBig":
        raise OsrmMatrixError("OSRM server table limit is too low for this run")
    if code != "Ok":
        raise OsrmMatrixError("OSRM did not resolve the table")
    if payload.get("fallback_speed_cells"):
        raise OsrmMatrixError("OSRM supplied estimated fallback connections")
    snap_max = max(
        _validate_waypoints(payload.get(field), points, snap_limit_m)
        for field in ("sources", "destinations")
    )
    matrix = _parse_matrix(payload.get("distances"), points)
    version = payload.get("data_version")
    return PreparedOsrmProvider(
        destinations, matrix, data_origin,
        version if isinstance(version, str) else None, snap_max, snap_limit_m,
    )


def _finite_number(value: object) -> TypeGuard[int | float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate_waypoints(
    raw: object, points: list[Destination], snap_limit_m: float,
) -> float:
    if not isinstance(raw, list) or len(raw) != len(points):
        raise OsrmMatrixError("OSRM returned an invalid waypoint count")
    max_displacement = 0.0
    for waypoint, point in zip(raw, points, strict=True):
        if not isinstance(waypoint, dict):
            raise OsrmMatrixError(f"No road access point for {point.id}")
        distance = waypoint.get("distance")
        location = waypoint.get("location")
        if (
            not _finite_number(distance)
            or distance < 0
            or not isinstance(location, list)
            or len(location) != 2
            or not all(_finite_number(value) for value in location)
            or not -180 <= location[0] <= 180
            or not -90 <= location[1] <= 90
        ):
            raise OsrmMatrixError(
                f"OSRM returned an invalid snap for {point.id}"
            )
        lon, lat = location
        snapped = Destination(point.id, "", lat, lon)
        displacement = max(distance, haversine_km(point, snapped) * 1000)
        max_displacement = max(max_displacement, displacement)
        if displacement > snap_limit_m:
            raise OsrmMatrixError(
                f"Road access for {point.id} is {displacement:.1f} m away "
                f"(limit {snap_limit_m:g} m)"
            )
    return max_displacement


def _parse_matrix(raw: object, points: list[Destination]) -> DistanceMatrix:
    if not isinstance(raw, list) or len(raw) != len(points):
        raise OsrmMatrixError("OSRM returned an invalid matrix row count")
    matrix: DistanceMatrix = {}
    for origin, row in zip(points, raw, strict=True):
        if not isinstance(row, list) or len(row) != len(points):
            raise OsrmMatrixError(
                "OSRM returned an invalid matrix column count"
            )
        for target, metres in zip(points, row, strict=True):
            pair = f"{origin.id} -> {target.id}"
            if metres is None:
                raise OsrmMatrixError(f"Road connection unavailable: {pair}")
            if not _finite_number(metres) or metres < 0:
                raise OsrmMatrixError(f"Invalid road distance: {pair}")
            if origin.id == target.id and metres != 0:
                raise OsrmMatrixError(f"Nonzero road self-distance: {pair}")
            matrix[origin.id, target.id] = metres / 1000
    return matrix
