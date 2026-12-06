"""Compare a controlled scenario with straight-line and road distances."""

import argparse
import json
from dataclasses import asdict
from datetime import date, datetime
from functools import partial
from pathlib import Path
from typing import Any

from synaplogix.models import Destination, Fleet, Order, OrderLine, Product
from synaplogix.routing import kpis

from app.optim.distances import DistanceProvider, HaversineProvider
from app.optim.osrm_distances import (
    prepare_osrm_provider,
    request_local_table,
)
from app.optim.runs import Problem, Solution, solve

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "tests" / "fixtures" / "osrm" / "controlled.json"
)
PUBLIC_ROAD_ACCESS = FIXTURE.with_name("public_road_access.json")
ALGORITHMS = ("clarke_wright", "metaheuristic", "ortools")
SECONDS = 2


def controlled_problem(locations: dict[str, list[float]]) -> Problem:
    """Five synthetic deliveries with a common expiry and fixed departure."""
    destinations = {
        key: Destination(key, key, lat, lon)
        for key, (lat, lon) in locations.items()
    }
    return Problem(
        orders=[
            Order(f"O{i}", date(2026, 11, 1), f"C{i}", dest,
                  [OrderLine("P1", 10)])
            for i, dest in enumerate(("A", "B", "C", "D", "E"), start=1)
        ],
        products={"P1": Product("P1", "Synthetic product", 1.0, 0, 1)},
        destinations=destinations,
        fleet=Fleet(30, 50.0, 0, max_driving_hours=9),
        not_before=datetime(2026, 11, 2, 20, 30),
        seed=101,
    )


def route_details(solution: Solution) -> list[dict[str, Any]]:
    """Report each route's stop order, arrival and expiry margin."""
    instance = solution.instance
    details = []
    for route in solution.routes:
        _, km, arrivals = instance.evaluate(route)
        stops = []
        for order, arrival in zip(route, arrivals, strict=True):
            margin = (instance.deadline[order] - arrival).total_seconds()
            stops.append({
                "order": order,
                "destination": instance.destination[order],
                "arrival": arrival.isoformat(timespec="seconds"),
                "expiry_margin_hours": round(margin / 3600, 3),
            })
        details.append({"kilometres": round(km, 1), "stops": stops})
    return details


def compare(
    problem: Problem, road_provider: DistanceProvider,
) -> list[dict[str, Any]]:
    """Compare both providers using the same baseline scenario and budget."""
    results = []
    for provider in (HaversineProvider(), road_provider):
        for algorithm in ALGORITHMS:
            solution = solve(
                problem, algorithm, SECONDS, distance_provider=provider,
            )
            if solution.validation_errors:
                raise ValueError(f"{algorithm}: {solution.validation_errors}")
            indicators = kpis(solution.instance, solution.routes)
            results.append({
                "algorithm": algorithm,
                "distance_source": asdict(solution.distance_source),
                "reference_fallback": solution.fallback,
                "trucks": indicators["trucks"],
                "kilometres": indicators["km"],
                "hours": indicators["hours"],
                "average_expiry_margin_hours": indicators["avg_margin_h"],
                "orders_served": len(solution.feasible),
                "orders_infeasible": solution.infeasible,
                "routes": route_details(solution),
                "computation_seconds": round(solution.computation_time_s, 3),
            })
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local-osrm-port", type=int,
        metavar="PORT",
        help="use a car-profile OSRM already running on 127.0.0.1",
    )
    parser.add_argument(
        "--public-road-access", action="store_true",
        help="use the public-road coordinate variant with local OSRM",
    )
    args = parser.parse_args()
    port = args.local_osrm_port
    if port is not None and not 1 <= port <= 65535:
        parser.error("--local-osrm-port must be between 1 and 65535")
    if args.public_road_access and port is None:
        parser.error("--public-road-access requires --local-osrm-port")
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    locations = fixture["locations"]
    if args.public_road_access:
        variant = json.loads(PUBLIC_ROAD_ACCESS.read_text(encoding="utf-8"))
        locations = locations | {
            key: point["coordinates"] for key, point in variant.items()
        }
    problem = controlled_problem(locations)

    def fixture_table(_path: str) -> object:
        return fixture["table"]

    try:
        if port is None:
            provider = prepare_osrm_provider(
                problem.destinations, fixture_table, data_origin="fixture",
            )
        else:
            provider = prepare_osrm_provider(
                problem.destinations,
                partial(request_local_table, port),
                data_origin="local_osrm",
            )
        results = compare(problem, provider)
    except ValueError as error:
        parser.exit(1, f"Comparison failed: {error}\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
