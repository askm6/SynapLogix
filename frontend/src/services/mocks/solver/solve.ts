/**
 * Runs one optimization end to end (section 4.3 steps 3-6) and returns the entities the API would
 * return: routes, stops, infeasible orders and KPIs. Shared by the Web Worker and the unit tests.
 *
 * As the backend: the cost is the diesel (fleet.fuel_l_per_100km at fuel_price_eur_l, the price in Mataró
 * when the run is made), the sales are those of the orders served (quantity x sale price of each line), the
 * profit is sales - diesel, and the lost sales are those of the infeasible orders.
 */
import type { Algorithm } from '@/types/entities';
import type { InfeasibleOrder, RouteDetail, RunKpis } from '@/types/api';
import type { Stop } from '@/types/entities';
import {
  buildInstance,
  clarkeWright,
  evaluate,
  infeasibleOrders,
  simulatedAnnealing,
  truckLowerBound,
  validateSolution,
  withRestBreaks,
  type SolverInput,
} from './core';

export interface SolveRequest extends SolverInput {
  run_id: string;
  algorithm: Algorithm;
  time_limit_s: number;
  seed: number;
  /** Diesel in Mataró, EUR/L, and whether it was read live. */
  fuel_price_eur_l: number;
  fuel_price_status: RunKpis['fuel_price_status'];
}

export interface SolveResult {
  routes: RouteDetail[];
  stops: Stop[];
  infeasible: InfeasibleOrder[];
  kpis: RunKpis;
  n_trucks: number;
  total_km: number;
  total_cost: number;
  computation_time_s: number;
  validation_errors: string[];
}

const HOUR = 3_600_000;
const round = (x: number, digits: number) => Math.round(x * 10 ** digits) / 10 ** digits;

/** Naive ISO date-time (no time zone), as the backend serializes Python datetimes. */
export const toIso = (ms: number) => new Date(ms).toISOString().slice(0, 19);

export function solve(request: SolveRequest, onProgress: (fraction: number) => void = () => {}): SolveResult {
  const started = performance.now();
  const inst = buildInstance(request);
  const infeasible = infeasibleOrders(inst);
  const feasible = inst.orderIds.filter((o) => !infeasible.has(o));
  onProgress(0.02);
  let routes = clarkeWright(inst, feasible);
  if (request.algorithm === 'clarke_wright') {
    onProgress(1);
  } else {
    // The time budget leaves room for building the result; the progress maps to 5-100 %.
    routes = simulatedAnnealing(inst, routes, request.time_limit_s, request.seed, (f) =>
      onProgress(0.05 + 0.95 * f),
    );
  }
  const validationErrors = validateSolution(inst, routes, feasible);

  const litresPerKm = request.fleet.fuel_l_per_100km / 100;
  const costPerKm = litresPerKm * request.fuel_price_eur_l;
  const price = new Map(request.products.map((p) => [p.product_id, p.sale_price]));
  const sales = new Map<string, number>();
  for (const line of request.lines) {
    sales.set(line.order_id, (sales.get(line.order_id) ?? 0) + line.quantity * price.get(line.product_id)!);
  }
  let revenue = 0;

  const routeRows: RouteDetail[] = [];
  const stops: Stop[] = [];
  let totalKm = 0;
  let totalHours = 0;
  let loadSum = 0;
  let marginSum = 0;
  routes.forEach((route, index) => {
    const { km, arrivals } = evaluate(inst, route);
    const units = route.reduce((sum, o) => sum + inst.units.get(o)!, 0);
    const duration = withRestBreaks(inst.fleet, km / inst.fleet.speed_kmh);
    const departure = Math.max(...route.map((o) => inst.departure.get(o)!));
    const routeId = `${request.run_id}-R${String(index + 1).padStart(3, '0')}`;
    const routeRevenue = route.reduce((sum, o) => sum + (sales.get(o) ?? 0), 0);
    revenue += routeRevenue;
    routeRows.push({
      route_id: routeId,
      run_id: request.run_id,
      truck_number: index + 1,
      km: round(km, 1),
      duration_h: round(duration, 1),
      units,
      load_factor: round(units / inst.fleet.capacity_units, 3),
      departure_at: toIso(departure),
      return_at: toIso(departure + duration * HOUR),
      fuel_litres: round(km * litresPerKm, 1),
      fuel_cost: round(km * costPerKm, 2),
      revenue: round(routeRevenue, 2),
    });
    route.forEach((orderId, k) => {
      const margin = (inst.deadline.get(orderId)! - arrivals[k]) / HOUR;
      marginSum += margin;
      stops.push({
        route_id: routeId,
        stop_order: k + 1,
        destination_id: inst.destination.get(orderId)!,
        order_id: orderId,
        estimated_arrival: toIso(arrivals[k]),
        expiry_margin_h: round(margin, 1),
      });
    });
    totalKm += km;
    totalHours += duration;
    loadSum += units / inst.fleet.capacity_units;
  });

  const n = routes.length;
  const fuelCost = totalKm * costPerKm;
  const lostRevenue = [...infeasible.keys()].reduce((sum, o) => sum + (sales.get(o) ?? 0), 0);
  return {
    routes: routeRows,
    stops,
    infeasible: [...infeasible].map(([order_id, reason]) => ({
      order_id,
      reason,
      destination_id: inst.destination.get(order_id)!,
      units: inst.units.get(order_id)!,
    })),
    kpis: {
      total_hours: round(totalHours, 1),
      avg_load_factor: n ? round(loadSum / n, 3) : 0,
      avg_expiry_margin_h: stops.length ? round(marginSum / stops.length, 1) : 0,
      orders_served: stops.length,
      orders_infeasible: infeasible.size,
      lower_bound: truckLowerBound(inst, feasible),
      fuel_l_per_100km: request.fleet.fuel_l_per_100km,
      fuel_litres: round(totalKm * litresPerKm, 1),
      fuel_price_eur_l: request.fuel_price_eur_l,
      fuel_price_status: request.fuel_price_status,
      revenue: round(revenue, 2),
      lost_revenue: round(lostRevenue, 2),
      profit: round(revenue - fuelCost, 2),
    },
    n_trucks: n,
    total_km: round(totalKm, 1),
    total_cost: round(fuelCost, 2),
    computation_time_s: round((performance.now() - started) / 1000, 3),
    validation_errors: validationErrors,
  };
}
