/**
 * Contract test against the real backend: the interface's own HTTP client (which validates every response
 * with schemas.ts) calls every endpoint of the FastAPI backend and every flow the screens use.
 *
 * Read-only checks are enabled with VITE_LIVE_API=1:
 *   VITE_LIVE_API=1 VITE_API_URL=http://localhost:8000 npx vitest run src/services/api/live.test.ts
 *
 * The write cases also require VITE_LIVE_API_WRITE=1 and a loopback API
 * whose health endpoint identifies the disposable SynapLogixTests database.
 */
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { ApiError } from './client';
import { httpApi as api } from './index';
import type { Algorithm, RunDetail } from '@/types/api';

const LIVE = import.meta.env.VITE_LIVE_API === '1';
const WRITE = import.meta.env.VITE_LIVE_API_WRITE === '1';
const created: string[] = [];

async function finished(runId: string, timeoutMs = 60_000): Promise<RunDetail> {
  const end = Date.now() + timeoutMs;
  let last = 0;
  while (Date.now() < end) {
    const detail = await api.results.get(runId);
    expect(detail.progress, 'progress never goes back').toBeGreaterThanOrEqual(last);
    last = detail.progress;
    if (detail.status === 'done' || detail.status === 'failed') return detail;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`${runId} did not finish`);
}

async function rejection(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise;
  } catch (error) {
    expect(error).toBeInstanceOf(ApiError);
    return error as ApiError;
  }
  throw new Error('the call did not fail');
}

describe.skipIf(!LIVE)('live backend', { timeout: 180_000 }, () => {
  beforeAll(async () => {
    if (!WRITE) return;
    const url = new URL(import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000');
    if (url.protocol !== 'http:' || !['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname)) {
      throw new Error('Write tests require a loopback API on the disposable SQL Server.');
    }
    const health = await fetch(url.href.replace(/\/$/, '') + '/health', { redirect: 'error' });
    const status = await health.json();
    if (!health.ok || status.database?.name !== 'SynapLogixTests') {
      throw new Error('Write tests require the disposable SynapLogixTests database.');
    }
  });

  afterAll(async () => {
    for (const scenarioId of created) await api.scenarios.remove(scenarioId).catch(() => undefined);
  });

  it('serves the catalog with the depot first', async () => {
    const [products, destinations] = await Promise.all([api.products.list(), api.destinations.list()]);
    expect(products.length).toBeGreaterThanOrEqual(10_000);
    expect(destinations[0]).toMatchObject({ destination_id: 'D000', latitude: 41.5381, longitude: 2.4447 });
    expect(new Set(products.map((p) => p.product_id)).size).toBe(products.length);
    expect(new Set(destinations.map((d) => d.destination_id)).size).toBe(destinations.length);
  });

  it('serves the class scenario, its orders and lines consistently', async () => {
    const scenarios = await api.scenarios.list();
    const bdia = scenarios.find((s) => s.scenario_id === 'BDIA');
    expect(bdia).toMatchObject({ name: 'BDIADelivery', type: 'real', seed: null, n_orders: 133, n_lines: 17_689 });
    const [orders, lines] = await Promise.all([api.orders.list('BDIA'), api.orders.lines('BDIA')]);
    expect(orders).toHaveLength(bdia!.n_orders);
    expect(lines).toHaveLength(bdia!.n_lines);
    expect(lines.reduce((sum, l) => sum + l.quantity, 0)).toBe(bdia!.total_units);
    const orderIds = new Set(orders.map((o) => o.order_id));
    expect(lines.every((l) => orderIds.has(l.order_id) && (l.line_number ?? 0) > 0)).toBe(true);
    // Each order's totals, added up by the server, match its lines.
    for (const order of orders) {
      const own = lines.filter((l) => l.order_id === order.order_id);
      expect([order.n_lines, order.units]).toEqual([own.length, own.reduce((sum, l) => sum + l.quantity, 0)]);
    }
  });

  it('serves the fleet: the current one is the newest saved', async () => {
    const [fleets, current] = await Promise.all([api.fleet.list(), api.fleet.current()]);
    expect(fleets[0]).toEqual(current);
    expect(fleets.at(-1)).toEqual({
      fleet_id: 'F001',
      capacity_units: 60_000,
      speed_kmh: 70,
      fuel_l_per_100km: 32,
      max_driving_hours: null,
    });
  });

  it('serves the fuel prices of Mataró, with diesel first', async () => {
    const fuel = await api.fuel.prices();
    expect(fuel.municipality).toBe('Mataró');
    expect(['live', 'stale', 'reference']).toContain(fuel.status);
    expect(fuel.fuels[0]).toMatchObject({ code: 'gasoleo_a', average: fuel.diesel_eur_l });
  });

  it.skipIf(!WRITE)('generates a scenario and optimizes it with the three algorithms', async () => {
    const scenario = await api.scenarios.generate({
      name: 'Live contract test',
      n_orders: 40,
      mean_lines: 3,
      max_units: 500,
      seed: 11,
    });
    created.push(scenario.scenario_id);
    expect(scenario).toMatchObject({ type: 'training', seed: 11, n_orders: 40 });
    const [orders, lines] = await Promise.all([
      api.orders.list(scenario.scenario_id),
      api.orders.lines(scenario.scenario_id),
    ]);
    expect(orders).toHaveLength(40);
    expect(lines).toHaveLength(scenario.n_lines);

    const fleet = await api.fleet.current();
    for (const algorithm of ['clarke_wright', 'metaheuristic', 'ortools'] as Algorithm[]) {
      const started = await api.optimize.start({
        scenario_id: scenario.scenario_id,
        fleet_id: fleet.fleet_id,
        algorithm,
        time_limit_s: 2,
      });
      expect(['queued', 'running']).toContain(started.status);
      const detail = await finished(started.run_id);
      expect(detail.status, `${algorithm}: ${JSON.stringify(detail)}`).toBe('done');
      expect(detail.run).toMatchObject({ run_id: started.run_id, algorithm, scenario_id: scenario.scenario_id });
      expect(detail.validation_errors).toEqual([]);
      expect(detail.kpis!.orders_served + detail.kpis!.orders_infeasible).toBe(40);
      expect(detail.stops).toHaveLength(detail.kpis!.orders_served);
      expect(detail.routes).toHaveLength(detail.run.n_trucks);
      expect(detail.run.n_trucks).toBeGreaterThanOrEqual(detail.kpis!.lower_bound);
      // Planned from now in Mataró; costs are the diesel at the price of now; profit = sales - diesel.
      expect(detail.routes.every((r) => r.departure_at >= detail.run.created_at)).toBe(true);
      const k = detail.kpis!;
      expect(detail.run.total_cost).toBeCloseTo(k.fuel_litres! * k.fuel_price_eur_l!, 0);
      expect(k.profit).toBeCloseTo(k.revenue! - detail.run.total_cost, 1);
      const listed = await api.results.list();
      expect(listed[0]).toEqual(detail.run);
    }
  });

  it.skipIf(!WRITE)('imports orders into a scenario and reports invalid rows like the import screen', async () => {
    const [products, destinations] = await Promise.all([api.products.list(), api.destinations.list()]);
    const product = products[6].product_id;
    const destination = destinations[25].destination_id;
    const result = await api.orders.import({
      scenario: { name: 'Live import test', type: 'real' },
      orders: [{ order_id: 'L-1', order_date: '2026-11-20', customer_id: 'C1', destination_id: destination }],
      order_lines: [{ order_id: 'L-1', product_id: product, quantity: 3 }],
    });
    expect(result).toMatchObject({ dataset: 'orders', imported: 1, errors: [] });
    created.push(result.scenario!.scenario_id);
    expect(await api.orders.lines(result.scenario!.scenario_id)).toEqual([
      { order_id: 'L-1', line_number: 1, product_id: product, quantity: 3 },
    ]);

    const invalid = await api.orders.import({
      scenario: { name: 'Invalid', type: 'real' },
      orders: [{ order_id: 'L-2', order_date: '2026-02-31', customer_id: 'C1', destination_id: 'NOPE' }],
      order_lines: [{ order_id: 'L-2', product_id: product, quantity: 0 }],
    });
    expect(invalid.imported).toBe(0);
    expect(invalid.scenario).toBeNull();
    expect(invalid.errors.map((e) => `${e.row}:${e.field}:${e.code}`)).toEqual([
      '2:order_date:invalid_date',
      '2:destination_id:unknown_id',
      '2:order_lines.quantity:not_positive',
    ]);
  });

  it.skipIf(!WRITE)('answers errors in the contract format', async () => {
    const unknown = await rejection(api.orders.list('NOPE'));
    expect([unknown.status, unknown.field]).toEqual([404, 'scenario_id']);
    const invalid = await rejection(
      api.optimize.start({ scenario_id: 'BDIA', fleet_id: 'F001', algorithm: 'genetic' as Algorithm, time_limit_s: 5 }),
    );
    expect([invalid.status, invalid.field]).toEqual([422, 'algorithm']);
    const fixed = await rejection(api.scenarios.remove('BDIA'));
    expect([fixed.status, fixed.field]).toEqual([409, 'scenario_id']);
    expect((await rejection(api.results.get('RUN9999'))).status).toBe(404);
  });
});
