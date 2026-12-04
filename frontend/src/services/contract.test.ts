/**
 * The API contract as an executable check, for the backend:
 * 1. the mock service (what the interface was built against) returns exactly the shapes of schemas.ts;
 * 2. the HTTP client calls every endpoint with the method, path, query and body of the README table;
 * 3. FastAPI errors, network failures and contract mismatches become an ApiError the screens can show.
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { httpApi } from './api';
import { ApiError } from './api/client';
import * as schema from './api/schemas';
import { mockApi } from './mocks';

describe('mock service follows the API contract', () => {
  it('returns every response in the shape the backend must send', async () => {
    schema.productsSchema.parse(await mockApi.products.list());
    schema.destinationsSchema.parse(await mockApi.destinations.list());
    const scenarios = schema.scenarioSummariesSchema.parse(await mockApi.scenarios.list());
    const s1 = scenarios[0].scenario_id;
    const orders = schema.ordersSchema.parse(await mockApi.orders.list(s1));
    const lines = schema.orderLinesSchema.parse(await mockApi.orders.lines(s1));
    // Each order's lines and units, as the server adds them up.
    const first = lines.filter((l) => l.order_id === orders[0].order_id);
    expect([orders[0].n_lines, orders[0].units]).toEqual([
      first.length,
      first.reduce((sum, l) => sum + l.quantity, 0),
    ]);
    expect(orders.reduce((sum, o) => sum + o.n_lines, 0)).toBe(lines.length);
    const fleet = schema.fleetConfigSchema.parse(await mockApi.fleet.current());
    schema.fleetsSchema.parse(await mockApi.fleet.list());
    schema.fuelPricesSchema.parse(await mockApi.fuel.prices());
    const started = schema.optimizeResponseSchema.parse(
      await mockApi.optimize.start({
        scenario_id: s1,
        fleet_id: fleet.fleet_id,
        algorithm: 'clarke_wright',
        time_limit_s: 1,
      }),
    );
    let detail = schema.runDetailSchema.parse(await mockApi.results.get(started.run_id));
    for (let i = 0; i < 100 && detail.status !== 'done'; i++) {
      await new Promise((r) => setTimeout(r, 100));
      detail = schema.runDetailSchema.parse(await mockApi.results.get(started.run_id));
    }
    expect(detail.status).toBe('done');
    expect(detail.routes.length).toBe(detail.run.n_trucks);
    // The cost is the diesel; the profit, sales minus diesel (as the backend).
    expect(detail.kpis!.profit).toBeCloseTo(detail.kpis!.revenue! - detail.run.total_cost, 1);
    schema.runsSchema.parse(await mockApi.results.list());
  }, 30_000);

  it('deletes the runs of a deleted scenario, as the database does', async () => {
    const scenario = await mockApi.scenarios.generate({
      name: 'Borrar',
      n_orders: 5,
      mean_lines: 2,
      max_units: 50,
      seed: 3,
    });
    const fleet = await mockApi.fleet.current();
    const { run_id } = await mockApi.optimize.start({
      scenario_id: scenario.scenario_id,
      fleet_id: fleet.fleet_id,
      algorithm: 'clarke_wright',
      time_limit_s: 1,
    });
    for (let i = 0; i < 100 && (await mockApi.results.get(run_id)).status !== 'done'; i++)
      await new Promise((r) => setTimeout(r, 100));
    expect((await mockApi.results.list()).map((r) => r.run_id)).toContain(run_id);
    await mockApi.scenarios.remove(scenario.scenario_id);
    expect((await mockApi.results.list()).map((r) => r.run_id)).not.toContain(run_id);
  }, 30_000);
});

describe('HTTP client', () => {
  afterEach(() => vi.unstubAllGlobals());

  /** Records each request and answers with the given body. */
  function stubFetch(body: unknown, status = 200) {
    const calls: { method: string; url: string; body?: unknown }[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init: RequestInit) => {
        calls.push({
          method: init.method ?? 'GET',
          url,
          body: init.body ? JSON.parse(String(init.body)) : undefined,
        });
        return new Response(status === 204 ? null : JSON.stringify(body), { status });
      }),
    );
    return calls;
  }

  const run = {
    run_id: 'RUN0001',
    scenario_id: 'S1',
    fleet_id: 'F001',
    algorithm: 'clarke_wright',
    n_trucks: 0,
    total_km: 0,
    total_cost: 0,
    computation_time_s: 0,
    created_at: '2026-11-25T10:00:00',
  };

  it('calls every endpoint of the contract with its method, path, query and body', async () => {
    const cases: [() => Promise<unknown>, string, string, unknown][] = [
      [() => httpApi.products.list(), 'GET', '/products', []],
      [
        () => httpApi.products.import([]),
        'POST',
        '/products/import',
        { dataset: 'products', imported: 0, errors: [] },
      ],
      [() => httpApi.destinations.list(), 'GET', '/destinations', []],
      [
        () => httpApi.destinations.import([]),
        'POST',
        '/destinations/import',
        { dataset: 'destinations', imported: 0, errors: [] },
      ],
      [() => httpApi.orders.list('S1'), 'GET', '/orders?scenario_id=S1', []],
      [() => httpApi.orders.lines('S1'), 'GET', '/orders/lines?scenario_id=S1', []],
      [
        () => httpApi.orders.import({ scenario: { name: 'X', type: 'real' }, orders: [], order_lines: [] }),
        'POST',
        '/orders/import',
        { dataset: 'orders', imported: 0, errors: [], scenario: null },
      ],
      [() => httpApi.scenarios.list(), 'GET', '/scenarios', []],
      [() => httpApi.fleet.list(), 'GET', '/fleet', []],
      [
        () => httpApi.fleet.current(),
        'GET',
        '/fleet/current',
        { fleet_id: 'F001', capacity_units: 60000, speed_kmh: 70, fuel_l_per_100km: 32, max_driving_hours: null },
      ],
      [
        () => httpApi.fuel.prices(),
        'GET',
        '/fuel-prices',
        {
          municipality: 'Mataró',
          status: 'live',
          source: 'Ministerio',
          published_at: '2026-12-04T12:10:05',
          read_at: '2026-12-04T12:15:00',
          stations: 3,
          diesel_eur_l: 1.439,
          fuels: [{ code: 'gasoleo_a', name: 'Gasoleo A', average: 1.439, min: 1.419, max: 1.459, stations: 3 }],
        },
      ],
      [
        () =>
          httpApi.optimize.start({
            scenario_id: 'S1',
            fleet_id: 'F001',
            algorithm: 'ortools',
            time_limit_s: 30,
          }),
        'POST',
        '/optimize',
        { run_id: 'RUN0001', status: 'queued' },
      ],
      [() => httpApi.results.list(), 'GET', '/results', [run]],
    ];
    for (const [call, method, path, answer] of cases) {
      const calls = stubFetch(answer);
      await call();
      expect(calls).toHaveLength(1);
      expect(calls[0].method).toBe(method);
      expect(new URL(calls[0].url).pathname + new URL(calls[0].url).search).toBe(path);
    }
    const calls = stubFetch(null, 204);
    await httpApi.results.remove('RUN 1');
    await httpApi.scenarios.remove('GEN0002');
    expect(calls.map((c) => `${c.method} ${new URL(c.url).pathname}`)).toEqual([
      'DELETE /results/RUN%201',
      'DELETE /scenarios/GEN0002',
    ]);
  });

  it('sends the body of POST /optimize as JSON', async () => {
    const calls = stubFetch({ run_id: 'RUN0002', status: 'queued' });
    const body = {
      scenario_id: 'S1',
      fleet_id: 'F001',
      algorithm: 'metaheuristic' as const,
      time_limit_s: 10,
    };
    expect(await httpApi.optimize.start(body)).toEqual({ run_id: 'RUN0002', status: 'queued' });
    expect(calls[0].body).toEqual(body);
  });

  it('turns FastAPI errors into ApiError with the message and the field', async () => {
    stubFetch({ detail: { message: 'capacity must be positive', field: 'capacity_units' } }, 422);
    const error = await httpApi.fleet
      .save({ capacity_units: 0, speed_kmh: 70, fuel_l_per_100km: 32, max_driving_hours: null })
      .catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      message: 'capacity must be positive',
      field: 'capacity_units',
    });
  });

  it('reports a response that does not follow the contract, naming the endpoint and the field', async () => {
    stubFetch([{ ...run, total_km: 'many' }]);
    const error = await httpApi.results.list().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toMatch(/GET \/results .*0\.total_km/);
  });

  it('reports a backend that cannot be reached', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))),
    );
    await expect(httpApi.products.list()).rejects.toMatchObject({ status: 0, message: 'network' });
  });
});
