"""Distance providers used by optimization.

Matrices contain kilometres for every ordered pair of locations.
Missing connections are rejected instead of being invented.
"""

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, Protocol

from synaplogix.models import Destination
from synaplogix.routing import ROAD_FACTOR, distance_matrix

DistanceProviderName = Literal["haversine", "osrm"]
DistanceMatrix = dict[tuple[str, str], float]


@dataclass(frozen=True)
class HaversineSource:
    provider: Literal["haversine"]
    factor: float


@dataclass(frozen=True)
class FixedMatrixSource:
    provider: Literal["fixed_matrix"]
    matrix_sha256: str


@dataclass(frozen=True)
class OsrmSource:
    provider: Literal["osrm"]
    profile: Literal["car"]
    data_origin: Literal["fixture", "local_osrm"]
    matrix_sha256: str
    snap_limit_m: float
    max_displacement_m: float
    data_version: str | None


DistanceSource = HaversineSource | FixedMatrixSource | OsrmSource


def matrix_fingerprint(distances: DistanceMatrix) -> str:
    """Fingerprint the ordered pairs actually used, in kilometres."""
    entries = [
        (origin, target, float(value or 0).hex())
        for (origin, target), value in sorted(distances.items())
    ]
    payload = json.dumps(entries, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


class DistanceProvider(Protocol):
    def describe(self, distances: DistanceMatrix) -> DistanceSource:
        """Identify the provider and configuration of the built matrix."""
        ...

    def build(
        self,
        destinations: dict[str, Destination],
    ) -> DistanceMatrix:
        """Return a complete matrix in kilometres."""
        ...


@dataclass(frozen=True)
class HaversineProvider:
    """Use the existing geographic approximation and road factor."""

    factor: float = ROAD_FACTOR

    def describe(self, distances: DistanceMatrix) -> HaversineSource:
        return HaversineSource(provider="haversine", factor=self.factor)

    def build(
        self,
        destinations: dict[str, Destination],
    ) -> DistanceMatrix:
        if not math.isfinite(self.factor) or self.factor <= 0:
            raise ValueError("Distance factor must be finite and positive")

        for identifier, destination in destinations.items():
            if identifier != destination.id:
                raise ValueError(
                    f"Destination identifier mismatch: {identifier}"
                )

            if (
                not math.isfinite(destination.lat)
                or not -90 <= destination.lat <= 90
            ):
                raise ValueError(f"Invalid latitude: {identifier}")

            if (
                not math.isfinite(destination.lon)
                or not -180 <= destination.lon <= 180
            ):
                raise ValueError(f"Invalid longitude: {identifier}")

        return distance_matrix(destinations, factor=self.factor)


class FixedMatrixProvider:
    """Read supplied kilometres without assuming symmetric distances."""

    def __init__(
        self,
        distances: Mapping[tuple[str, str], float],
    ) -> None:
        self._distances = dict(distances)

    def describe(self, distances: DistanceMatrix) -> FixedMatrixSource:
        return FixedMatrixSource(
            provider="fixed_matrix",
            matrix_sha256=matrix_fingerprint(distances),
        )

    def build(
        self,
        destinations: dict[str, Destination],
    ) -> DistanceMatrix:
        result: DistanceMatrix = {}

        for origin, destination in destinations.items():
            if origin != destination.id:
                raise ValueError(f"Destination identifier mismatch: {origin}")

            for target in destinations:
                key = (origin, target)

                if key not in self._distances:
                    raise ValueError(f"Missing distance: {origin} -> {target}")

                value = self._distances[key]
                if not math.isfinite(value) or value < 0:
                    raise ValueError(f"Invalid distance: {origin} -> {target}")

                if origin == target and value != 0:
                    raise ValueError(f"Self-distance must be zero: {origin}")

                result[key] = value

        return result
