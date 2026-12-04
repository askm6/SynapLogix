"""OR-Tools routing solver for SynapLogix (algorithm "ortools" of POST /optimize).

The same problem as the core (synaplogix.routing): a homogeneous fleet leaves Mataró, each truck carries at
most its capacity in units, and every order must arrive before 23:59 on its expiry date. A truck leaves at
08:00 on the latest ready date among the orders it carries. The model has:

- one node per feasible order and the depot; arc cost in metres; a fixed cost per truck equal to the core's
  TRUCK_WEIGHT, so fewer trucks always come before fewer km (the same hierarchical objective);
- a capacity dimension (units);
- a departure dimension with no transit and no slack, so it holds one value along each route, the truck's
  departure: it must be at least each carried order's ready time (a bound on each node, so the model grows
  with orders plus trucks, not orders times trucks), and the time dimension starts from it;
- a time dimension in seconds: each order's arrival must be at most its deadline. Travel times are driving
  times rounded down to the second, so the model is a relaxation of the core: every route the core accepts
  (Clarke-Wright's included) is accepted here. With a daily driving limit, the rest breaks of Regulation (EC)
  No 561/2006 (as the core applies them) are not linear in the distance, a further relaxation. Every route is
  therefore re-checked with the core's exact times, and a route that would be late is split where needed
  (`repair`).

Distances and travel times are indexed by destination, not by order, so a scenario with thousands of orders
to the same 1,500 destinations needs matrices of at most 1,501 x 1,501.

The search starts from the Clarke-Wright solution (one vehicle per route, so OR-Tools can only keep or
reduce the trucks) and improves it with guided local search for what remains of the time limit after
building the model. The result is never worse than Clarke-Wright: if the repaired routes cost more (trucks
first, then km), the reference is kept.
"""
from __future__ import annotations

import time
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
    started = time.perf_counter()
    nodes = [DEPOT, *feasible]  # node 0 is the depot; node k is the order feasible[k - 1]
    places = list(dict.fromkeys([DEPOT, *(inst.destination[o] for o in feasible)]))
    place_index = {place: k for k, place in enumerate(places)}
    node_place = [0, *(place_index[inst.destination[o]] for o in feasible)]
    metres = [[round(inst.dist[a, b] * 1000) for b in places] for a in places]
    to_seconds = 3600 / inst.fleet.speed_kmh
    travel_s = [[int(inst.dist[a, b] * to_seconds) for b in places] for a in places]  # rounded down
    t0 = min(inst.departure[o] for o in feasible)

    def seconds_from_t0(moment: datetime) -> int:
        return int((moment - t0).total_seconds())

    departure = [0, *(seconds_from_t0(inst.departure[o]) for o in feasible)]
    deadline = [0, *(seconds_from_t0(inst.deadline[o]) for o in feasible)]
    horizon = max(deadline) + max(max(row) for row in travel_s) + 1

    node_of = {order: k for k, order in enumerate(nodes)}
    readable = [[node_of[o] for o in route] for route in initial if route]
    model = _Model(inst, nodes, node_place, metres, travel_s, departure, deadline, horizon, len(readable))
    remaining = max(1.0, seconds - (time.perf_counter() - started))
    found = model.search(readable, remaining)
    if found is None:
        return None
    found = repair(inst, found)
    return found if cost(inst, found) <= cost(inst, initial) else [list(r) for r in initial if r]


class _Model:
    def __init__(self, inst: Instance, nodes: list[str], node_place: list[int], metres: list[list[int]],
                 travel_s: list[list[int]], departure: list[int], deadline: list[int], horizon: int,
                 vehicles: int) -> None:
        self.nodes, self.vehicles = nodes, vehicles
        self.manager = manager = pywrapcp.RoutingIndexManager(len(nodes), vehicles, 0)
        self.routing = routing = pywrapcp.RoutingModel(manager)
        place = [node_place[manager.IndexToNode(i)] for i in range(routing.Size() + vehicles)]
        units = [0, *(inst.units[o] for o in nodes[1:])]

        def arc_metres(i: int, j: int) -> int:
            return metres[place[i]][place[j]]

        def arc_seconds(i: int, j: int) -> int:
            return travel_s[place[i]][place[j]]

        def load(i: int) -> int:
            return units[manager.IndexToNode(i)]

        # Keep the callbacks referenced: OR-Tools calls them for as long as the model lives.
        self._callbacks = (arc_metres, arc_seconds, load)
        routing.SetArcCostEvaluatorOfAllVehicles(routing.RegisterTransitCallback(arc_metres))
        routing.SetFixedCostOfAllVehicles(int(TRUCK_WEIGHT * 1000))
        routing.AddDimensionWithVehicleCapacity(
            routing.RegisterUnaryTransitCallback(load), 0, [inst.fleet.capacity_units] * vehicles, True, "Load"
        )
        routing.AddConstantDimensionWithSlack(0, horizon, 0, False, "Departure")
        routing.AddDimension(routing.RegisterTransitCallback(arc_seconds), horizon, horizon, False, "Time")
        leave, clock = routing.GetDimensionOrDie("Departure"), routing.GetDimensionOrDie("Time")
        for node in range(1, len(nodes)):
            index = manager.NodeToIndex(node)
            leave.CumulVar(index).SetMin(departure[node])
            clock.CumulVar(index).SetMax(deadline[node])
        solver = routing.solver()
        for vehicle in range(vehicles):
            solver.Add(clock.CumulVar(routing.Start(vehicle)) >= leave.CumulVar(routing.Start(vehicle)))

        self.params = pywrapcp.DefaultRoutingSearchParameters()
        self.params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        self.params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH

    def search(self, start_routes: list[list[int]], seconds: float) -> list[list[str]] | None:
        routing, manager = self.routing, self.manager
        self.params.time_limit.FromMilliseconds(max(1, int(seconds * 1000)))
        routing.CloseModelWithParameters(self.params)
        start = routing.ReadAssignmentFromRoutes(start_routes, True)
        solution = (
            routing.SolveFromAssignmentWithParameters(start, self.params) if start
            else routing.SolveWithParameters(self.params)
        )
        if solution is None:
            return None
        routes = []
        for vehicle in range(self.vehicles):
            index, route = solution.Value(routing.NextVar(routing.Start(vehicle))), []
            while not routing.IsEnd(index):
                route.append(self.nodes[manager.IndexToNode(index)])
                index = solution.Value(routing.NextVar(index))
            if route:
                routes.append(route)
        return routes
