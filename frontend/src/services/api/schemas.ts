/**
 * Runtime schemas of every API response, built on the entity schemas of section 4.4. The HTTP client
 * checks each response against them, so a backend that sends a missing field or a wrong type fails at the
 * call with the endpoint and the field named, instead of somewhere later in the interface.
 */
import { z } from 'zod';
import {
  destinationSchema,
  fleetConfigSchema,
  orderLineSchema,
  orderSchema,
  productSchema,
  routeSchema,
  runSchema,
  scenarioSchema,
  stopSchema,
} from '@/types/entities';

export const scenarioSummarySchema = scenarioSchema.extend({
  n_orders: z.number().int().nonnegative(),
  n_lines: z.number().int().nonnegative(),
  total_units: z.number().int().nonnegative(),
});

const rowErrorSchema = z.object({
  row: z.number().int(),
  field: z.string(),
  code: z.enum([
    'missing_column',
    'empty',
    'invalid_number',
    'not_positive',
    'invalid_date',
    'duplicate',
    'unknown_id',
  ]),
  value: z.string().optional(),
});

export const importResultSchema = z.object({
  dataset: z.enum(['products', 'destinations', 'orders', 'order_lines']),
  imported: z.number().int().nonnegative(),
  errors: z.array(rowErrorSchema),
});

export const ordersImportResultSchema = importResultSchema.extend({
  scenario: scenarioSummarySchema.nullable(),
});

const runStatusSchema = z.enum(['queued', 'running', 'done', 'failed']);
const fuelPriceStatusSchema = z.enum(['live', 'stale', 'reference']);

export const fuelPricesSchema = z.object({
  municipality: z.string(),
  status: fuelPriceStatusSchema,
  source: z.string(),
  published_at: z.string().nullable(),
  read_at: z.string().nullable(),
  stations: z.number().int().nonnegative(),
  diesel_eur_l: z.number().positive(),
  fuels: z.array(
    z.object({
      code: z.string(),
      name: z.string(),
      average: z.number().positive(),
      min: z.number().positive(),
      max: z.number().positive(),
      stations: z.number().int().nonnegative(),
    }),
  ),
});

export const optimizeResponseSchema = z.object({ run_id: z.string().min(1), status: runStatusSchema });

const routeDetailSchema = routeSchema.extend({
  departure_at: z.string(),
  return_at: z.string(),
  fuel_litres: z.number().nonnegative().nullable(),
  fuel_cost: z.number().nonnegative().nullable(),
  revenue: z.number().nonnegative().nullable(),
  geometry: z.array(z.tuple([z.number(), z.number()])).optional(),
});

const distanceSourceSchema = z.discriminatedUnion('provider', [
  z.object({ provider: z.literal('haversine'), factor: z.number().positive() }),
  z.object({ provider: z.literal('fixed_matrix'), matrix_sha256: z.string() }),
  z.object({
    provider: z.literal('osrm'),
    profile: z.literal('car'),
    data_origin: z.enum(['fixture', 'local_osrm']),
    matrix_sha256: z.string(),
    snap_limit_m: z.number().positive(),
    max_displacement_m: z.number().nonnegative(),
    data_version: z.string().nullable(),
  }),
]);

export const runDetailSchema = z.object({
  distance_source: distanceSourceSchema.optional(),
  error: z.string().optional(),
  run: runSchema,
  status: runStatusSchema,
  progress: z.number().min(0).max(1),
  message: z.enum(['fallback_reference', 'approximate_distances', 'mock_ortools']).optional(),
  scenario_name: z.string(),
  fleet: fleetConfigSchema,
  kpis: z
    .object({
      total_hours: z.number(),
      avg_load_factor: z.number(),
      avg_expiry_margin_h: z.number(),
      orders_served: z.number().int(),
      orders_infeasible: z.number().int(),
      lower_bound: z.number().int(),
      fuel_l_per_100km: z.number().nullable(),
      fuel_litres: z.number().nullable(),
      fuel_price_eur_l: z.number().nullable(),
      fuel_price_status: fuelPriceStatusSchema.nullable(),
      revenue: z.number().nullable(),
      lost_revenue: z.number().nullable(),
      profit: z.number().nullable(),
    })
    .nullable(),
  routes: z.array(routeDetailSchema),
  stops: z.array(stopSchema),
  infeasible: z.array(
    z.object({
      order_id: z.string(),
      destination_id: z.string(),
      units: z.number(),
      reason: z.enum(['does_not_fit', 'would_expire']),
    }),
  ),
  validation_errors: z.array(z.string()).optional(),
});

export const productsSchema = z.array(productSchema);
export const destinationsSchema = z.array(destinationSchema);
export const orderSummarySchema = orderSchema.extend({
  n_lines: z.number().int().nonnegative(),
  units: z.number().int().nonnegative(),
});
export const ordersSchema = z.array(orderSummarySchema);
export const orderLinesSchema = z.array(orderLineSchema);
export const scenarioSummariesSchema = z.array(scenarioSummarySchema);
export const fleetsSchema = z.array(fleetConfigSchema);
export const runsSchema = z.array(runSchema);
export { fleetConfigSchema };
