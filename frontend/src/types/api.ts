/**
 * Request and response shapes of the REST API. Each one is built on the entities of
 * `entities.ts`; extra fields are values the API computes for the interface (counts, KPIs, status)
 * and are documented in frontend/README.md ("API contract").
 */
import type {
  Algorithm,
  Destination,
  FleetConfig,
  Order,
  OrderLine,
  Product,
  Route,
  Run,
  Scenario,
  Stop,
} from './entities';

/** GET /scenarios: the scenario plus summary counts. */
/** GET /orders: an order with its number of lines and units, added up by the server. */
export interface OrderSummary extends Order {
  n_lines: number;
  units: number;
}

export interface ScenarioSummary extends Scenario {
  n_orders: number;
  n_lines: number;
  total_units: number;
}

/** POST /scenarios/generate (RF-05). */
export interface GenerateScenarioRequest {
  name: string;
  n_orders: number;
  mean_lines: number;
  max_units: number;
  seed: number;
}

/** Datasets that can be imported (RF-01 to RF-03). */
export type DatasetKind = 'products' | 'destinations' | 'orders' | 'order_lines';

/** One validation error, always tied to the row and field of the source file (RF-04). */
export interface RowError {
  row: number;
  field: string;
  code:
    | 'missing_column'
    | 'empty'
    | 'invalid_number'
    | 'not_positive'
    | 'invalid_date'
    | 'duplicate'
    | 'unknown_id';
  value?: string;
}

/** POST /products/import, /destinations/import, /orders/import. */
export interface ImportResult {
  dataset: DatasetKind;
  imported: number;
  errors: RowError[];
}

/** POST /orders/import body: orders and their lines go to a scenario. */
export interface OrdersImportRequest {
  scenario: Pick<Scenario, 'name' | 'type'>;
  orders: Omit<Order, 'scenario_id'>[];
  order_lines: OrderLine[];
}

/** POST /optimize (CU-05). */
export type DistanceProvider = 'haversine' | 'osrm';

export type DistanceSource =
  | { provider: 'haversine'; factor: number }
  | { provider: 'fixed_matrix'; matrix_sha256: string }
  | {
      provider: 'osrm';
      profile: 'car';
      data_origin: 'fixture' | 'local_osrm';
      matrix_sha256: string;
      snap_limit_m: number;
      max_displacement_m: number;
      data_version: string | null;
    };

export interface OptimizeRequest {
  distance_provider?: DistanceProvider;
  scenario_id: string;
  fleet_id: string;
  algorithm: Algorithm;
  time_limit_s: number;
}

export type RunStatus = 'queued' | 'running' | 'done' | 'failed';

/** POST /optimize returns at once; the client polls GET /results/{run_id} until status is done. */
export interface OptimizeResponse {
  run_id: string;
  status: RunStatus;
}

export type InfeasibleReason = 'does_not_fit' | 'would_expire';

export interface InfeasibleOrder {
  order_id: string;
  destination_id: string;
  units: number;
  reason: InfeasibleReason;
}

export type FuelPriceStatus = 'live' | 'stale' | 'reference';

/**
 * Global indicators of section 7.1 not already stored on the run row, and the run's fuel and money. The run's
 * total_cost is its diesel: fuel_litres x fuel_price_eur_l (the price in Mataró when it was made). profit is
 * revenue - total_cost. The fuel and money fields are null for runs made before fuel costs.
 */
export interface RunKpis {
  total_hours: number;
  avg_load_factor: number;
  avg_expiry_margin_h: number;
  orders_served: number;
  orders_infeasible: number;
  lower_bound: number;
  fuel_l_per_100km: number | null;
  fuel_litres: number | null;
  fuel_price_eur_l: number | null;
  fuel_price_status: FuelPriceStatus | null;
  /** Sales of the orders served. */
  revenue: number | null;
  /** Sales of the orders no truck can serve. */
  lost_revenue: number | null;
  profit: number | null;
}

/** GET /fuel-prices: the fuel prices of Mataró (the depot, where the trucks refuel), averaged over its stations. */
export interface FuelPrices {
  municipality: string;
  /** live; stale: the ministry's service is unavailable, last saved reading; reference: never read yet. */
  status: FuelPriceStatus;
  source: string;
  /** Mataró local time when the ministry published them. */
  published_at: string | null;
  read_at: string | null;
  stations: number;
  /** Gasóleo A, the trucks' fuel: the price the next run uses. */
  diesel_eur_l: number;
  fuels: { code: string; name: string; average: number; min: number; max: number; stations: number }[];
}

/** Route plus the times the simulator needs and an optional road geometry from OSRM. */
export interface RouteDetail extends Route {
  departure_at: string;
  return_at: string;
  /** Diesel of this truck: litres and cost, and the sales of the orders it carries (null before fuel costs). */
  fuel_litres: number | null;
  fuel_cost: number | null;
  revenue: number | null;
  /** [lat, lon] points of the road path (OSRM on the server). When absent, the browser asks the public OSRM servers. */
  geometry?: [number, number][];
}

/** GET /results/{run_id}. While running, only status, progress and run are filled. */
export interface RunDetail {
  distance_source?: DistanceSource;
  error?: string;
  run: Run;
  status: RunStatus;
  /** 0 to 1. */
  progress: number;
  /**
   * fallback_reference: the solver hit the time limit with no solution (ERR-07);
   * approximate_distances: OSRM was unavailable (ERR-06);
   * mock_ortools: mock mode only, OR-Tools is simulated with the in-browser metaheuristic.
   */
  message?: 'fallback_reference' | 'approximate_distances' | 'mock_ortools';
  scenario_name: string;
  fleet: FleetConfig;
  kpis: RunKpis | null;
  routes: RouteDetail[];
  stops: Stop[];
  infeasible: InfeasibleOrder[];
  /** Result of the independent validator (RNF-04). Empty means no constraint is violated. */
  validation_errors?: string[];
}

export type { Algorithm, Destination, FleetConfig, Order, OrderLine, Product, Route, Run, Scenario, Stop };
