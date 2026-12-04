/** HTTP implementation of the service contract: one call per FastAPI endpoint, each response validated. */
import type { Api } from '../types';
import { http } from './client';
import * as schema from './schemas';

export const httpApi: Api = {
  products: {
    list: () => http.get('/products', schema.productsSchema),
    import: (rows) => http.post('/products/import', schema.importResultSchema, rows),
  },
  destinations: {
    list: () => http.get('/destinations', schema.destinationsSchema),
    import: (rows) => http.post('/destinations/import', schema.importResultSchema, rows),
  },
  orders: {
    list: (scenarioId) => http.get('/orders', schema.ordersSchema, { scenario_id: scenarioId }),
    lines: (scenarioId) => http.get('/orders/lines', schema.orderLinesSchema, { scenario_id: scenarioId }),
    import: (request) => http.post('/orders/import', schema.ordersImportResultSchema, request),
  },
  scenarios: {
    list: () => http.get('/scenarios', schema.scenarioSummariesSchema),
    // Up to 5,000 orders of 500 lines: the server needs up to about half a minute to store them.
    generate: (request) => http.post('/scenarios/generate', schema.scenarioSummarySchema, request, 120_000),
    remove: (scenarioId) => http.delete(`/scenarios/${encodeURIComponent(scenarioId)}`),
  },
  fleet: {
    list: () => http.get('/fleet', schema.fleetsSchema),
    current: () => http.get('/fleet/current', schema.fleetConfigSchema),
    save: (config) => http.post('/fleet', schema.fleetConfigSchema, config),
  },
  optimize: {
    start: (request) => http.post('/optimize', schema.optimizeResponseSchema, request),
  },
  results: {
    list: () => http.get('/results', schema.runsSchema),
    get: (runId) => http.get(`/results/${encodeURIComponent(runId)}`, schema.runDetailSchema),
    remove: (runId) => http.delete(`/results/${encodeURIComponent(runId)}`),
  },
  fuel: {
    prices: () => http.get('/fuel-prices', schema.fuelPricesSchema),
  },
};
