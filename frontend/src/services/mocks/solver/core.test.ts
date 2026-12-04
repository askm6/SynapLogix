/**
 * The TypeScript port must reproduce the Python core on scenario S1: same infeasible orders and,
 * for the deterministic Clarke-Wright, the same routes and KPIs (reference_s1.json is written by the
 * Python core with scripts/build_mock_fixtures.py; rerun it whenever data/destinations.csv changes).
 */
import { describe, expect, it } from 'vitest';
import type { Destination, FleetConfig, Order, OrderLine, Product } from '@/types/entities';
import destinations from '../fixtures/destinations.json';
import products from '../fixtures/products.json';
import s1 from '../fixtures/scenario_s1.json';
import reference from '../fixtures/reference_s1.json';
import {
  buildInstance,
  clarkeWright,
  evaluate,
  haversineKm,
  infeasibleOrders,
  validateSolution,
} from './core';
import { solve } from './solve';

// The Python reference was computed at 1.10 EUR/km. 100 L/100 km of diesel at 1.10 EUR/L is exactly that cost
// per km, so the costs of the port and of the core can be compared to the cent.
const fleet: FleetConfig = {
  fleet_id: 'F001',
  capacity_units: reference.fleet.capacity_units,
  speed_kmh: reference.fleet.speed_kmh,
  fuel_l_per_100km: 100,
  max_driving_hours: reference.fleet.max_driving_hours,
};
const input = {
  orders: s1.orders as Order[],
  lines: s1.order_lines as OrderLine[],
  products: products as Product[],
  destinations: destinations as Destination[],
  fleet,
  fuel_price_eur_l: reference.fleet.cost_per_km,
  fuel_price_status: 'live' as const,
};

describe('mock solver (port of backend/synaplogix)', () => {
  it('computes Haversine distances (PU-09: Mataró-Madrid about 500 km)', () => {
    expect(haversineKm(41.5381, 2.4447, 40.4168, -3.7038)).toBeGreaterThan(500);
    expect(haversineKm(41.5381, 2.4447, 40.4168, -3.7038)).toBeLessThan(540);
  });

  it('marks the same infeasible orders as the Python core', () => {
    const inst = buildInstance(input);
    const infeasible = Object.fromEntries(
      [...infeasibleOrders(inst)].map(([id, reason]) => [id, reason.replace('_', ' ')]),
    );
    expect(infeasible).toEqual(reference.infeasible);
  });

  it('reproduces Clarke-Wright on S1 (same routes, km and cost)', () => {
    const inst = buildInstance(input);
    const infeasible = infeasibleOrders(inst);
    const feasible = inst.orderIds.filter((o) => !infeasible.has(o));
    const routes = clarkeWright(inst, feasible);
    // JavaScript and Python can differ in the last digit of sin/cos, which may flip an exact tie
    // between a route and its reverse (same stops, same km). Compare routes regardless of direction.
    const canonical = (rs: string[][]) =>
      rs.map((r) => [r.join('>'), [...r].reverse().join('>')].sort()[0]).sort();
    expect(canonical(routes)).toEqual(canonical(reference.routes));
    const km = routes.reduce((sum, r) => sum + evaluate(inst, r).km, 0);
    expect(Math.round(km * 10) / 10).toBe(reference.clarke_wright.km);
    expect(validateSolution(inst, routes, feasible)).toEqual([]);
  });

  it('builds a valid result with KPIs that match the Python core', () => {
    const result = solve({
      ...input,
      run_id: 'RUN0001',
      algorithm: 'clarke_wright',
      time_limit_s: 1,
      seed: 101,
    });
    expect(result.n_trucks).toBe(reference.clarke_wright.trucks);
    expect(result.total_cost).toBe(reference.clarke_wright.cost);
    expect(result.kpis.orders_served).toBe(reference.clarke_wright.orders);
    expect(result.kpis.avg_load_factor).toBe(reference.clarke_wright.load_factor);
    expect(result.validation_errors).toEqual([]);
    expect(result.stops.every((s) => s.expiry_margin_h >= 0)).toBe(true);
    // Diesel, sales and profit: per truck and in total, consistent with each other.
    const kpis = result.kpis;
    expect(kpis.fuel_litres).toBeCloseTo(result.total_km, 1); // 100 L/100 km: one litre per km
    expect(result.routes.reduce((sum, r) => sum + r.fuel_cost!, 0)).toBeCloseTo(result.total_cost, 0);
    const price = new Map((products as Product[]).map((p) => [p.product_id, p.sale_price]));
    const served = new Set(result.stops.map((s) => s.order_id));
    const sales = (s1.order_lines as OrderLine[])
      .filter((l) => served.has(l.order_id))
      .reduce((sum, l) => sum + l.quantity * price.get(l.product_id)!, 0);
    expect(kpis.revenue).toBeCloseTo(sales, 1);
    expect(kpis.profit).toBeCloseTo(kpis.revenue! - result.total_cost, 1);
    expect(kpis.lost_revenue).toBeGreaterThan(0); // S1 has 2 infeasible orders
  });

  it('plans from now: no truck leaves before not_before', () => {
    const now = '2026-11-20T10:30:00';
    const result = solve({ ...input, run_id: 'RUN0003', algorithm: 'clarke_wright', time_limit_s: 1, seed: 101, not_before: now });
    expect(result.routes.every((r) => r.departure_at >= now)).toBe(true);
    expect(result.validation_errors).toEqual([]);
  });

  it('never makes the reference worse with the metaheuristic', () => {
    const result = solve({
      ...input,
      run_id: 'RUN0002',
      algorithm: 'metaheuristic',
      time_limit_s: 1,
      seed: 101,
    });
    expect(result.n_trucks).toBeLessThanOrEqual(reference.clarke_wright.trucks);
    expect(result.validation_errors).toEqual([]);
  });
});
