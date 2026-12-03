"""OR-Tools routing solver for SynapLogix (algorithm "ortools" of POST /optimize).

The same problem as the core (synaplogix.routing): a homogeneous fleet leaves Mataró, each truck carries at
most its capacity in units, and every order must arrive before 23:59 on its expiry date. A truck leaves at
08:00 on the latest ready date among the orders it carries. The model has:

- one node per feasible order and the depot; arc cost in metres; a fixed cost per truck equal to the core's
  TRUCK_WEIGHT, so fewer trucks always come before fewer km (the same hierarchical objective);
- a capacity dimension (units);
- a time dimension in seconds: each order's arrival must be at most its deadline, and a truck's start must be
  at least the departure time of every order it carries (one constraint per order and truck);
- travel times are driving times. Without a daily driving limit they are exact. With one, the rest breaks
  of Regulation (EC) No 561/2006 (as the core applies them) are not linear in the distance, so the model is
  a relaxation: every route is then re-checked with the core's exact times, and a route that would be late
  is split where needed (`repair`).

The search starts from the Clarke-Wright solution (one vehicle per route, so OR-Tools can only keep or
reduce the trucks) and improves it with guided local search until the time limit. The result is never worse
than Clarke-Wright: if the repaired routes cost more (trucks first, then km), the reference is kept.
"""
from __future__ import annotations

import math
from datetime import datetime

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from synaplogix.data import DEPOT
from synaplogix.routing import TRUCK_WEIGHT, Instance, cost


def repair(inst: Instance, routes: list[list[str]]) -> list[list[str]]:
    """Splits every route the core finds infeasible into consecutive feasible pieces, in visiting order."""
    result = []
    for route in routes:
        if inst.evaluate(route)[0]:
            result.append(route)
            continue
        piece: list[str] = []
        for order in route:
            if piece and not inst.evaluate([*piece, order])[0]:
                result.append(piece)
                piece = []
            piece.append(order)
        result.append(piece)
    return result


def solve_ortools(inst: Instance, feasible: list[str], initial: list[list[str]], seconds: float) -> list[list[str]] | None:
    """Routes (lists of order ids) found by OR-Tools within `seconds`, or None if it found no solution."""
    if not feasible:
        return []
    nodes = [DEPOT, *feasible]  # node 0 is the depot; node k is the order feasible[k - 1]
    place = [DEPOT, *(inst.destination[o] for o in feasible)]
    metres = [[round(inst.dist[a, b] * 1000) for b in place] for a in place]
    travel_s = [[math.ceil(inst.dist[a, b] / inst.fleet.speed_kmh * 3600) for b in place] for a in place]
    t0 = min(inst.departure[o] for o in feasible)

    def seconds_from_t0(moment: datetime) -> int:
        return int((moment - t0).total_seconds())

    departure = [0, *(seconds_from_t0(inst.departure[o]) for o in feasible)]
    deadline = [0, *(seconds_from_t0(inst.deadline[o]) for o in feasible)]
    horizon = max(deadline) + max(max(row) for row in travel_s) + 1

    readable = [[nodes.index(o) for o in route] for route in initial if route]
    found = _search(metres, travel_s, departure, deadline, horizon, inst, nodes, len(readable), readable, seconds)
    if found is None:
        return None
    found = repair(inst, found)
    return found if cost(inst, found) <= cost(inst, initial) else [list(r) for r in initial if r]


def _search(metres, travel_s, departure, deadline, horizon, inst: Instance, nodes, vehicles: int,
            start_routes: list[list[int]], seconds: float) -> list[list[str]] | None:
    n = len(nodes)
    manager = pywrapcp.RoutingIndexManager(n, vehicles, 0)
    routing = pywrapcp.RoutingModel(manager)
    solver = routing.solver()

    def arc_metres(i: int, j: int) -> int:
        return metres[manager.IndexToNode(i)][manager.IndexToNode(j)]

    def arc_seconds(i: int, j: int) -> int:
        return travel_s[manager.IndexToNode(i)][manager.IndexToNode(j)]

    def units(i: int) -> int:
        node = manager.IndexToNode(i)
        return 0 if node == 0 else inst.units[nodes[node]]

    routing.SetArcCostEvaluatorOfAllVehicles(routing.RegisterTransitCallback(arc_metres))
    routing.SetFixedCostOfAllVehicles(int(TRUCK_WEIGHT * 1000))
    routing.AddDimensionWithVehicleCapacity(
        routing.RegisterUnaryTransitCallback(units), 0, [inst.fleet.capacity_units] * vehicles, True, "Load"
    )
    routing.AddDimension(routing.RegisterTransitCallback(arc_seconds), horizon, horizon, False, "Time")
    time = routing.GetDimensionOrDie("Time")
    for node in range(1, n):
        index = manager.NodeToIndex(node)
        time.CumulVar(index).SetMax(deadline[node])
        for vehicle in range(vehicles):
            on_vehicle = solver.IsEqualCstVar(routing.VehicleVar(index), vehicle)
            solver.Add(time.CumulVar(routing.Start(vehicle)) >= on_vehicle * departure[node])

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.FromMilliseconds(max(1, int(seconds * 1000)))
    routing.CloseModelWithParameters(params)

    start = routing.ReadAssignmentFromRoutes(start_routes, True)
    solution = (
        routing.SolveFromAssignmentWithParameters(start, params) if start else routing.SolveWithParameters(params)
    )
    if solution is None:
        return None
    routes = []
    for vehicle in range(vehicles):
        index, route = solution.Value(routing.NextVar(routing.Start(vehicle))), []
        while not routing.IsEnd(index):
            route.append(nodes[manager.IndexToNode(index)])
            index = solution.Value(routing.NextVar(index))
        if route:
            routes.append(route)
    return routes
