/** TanStack Query hooks over the service layer. Query keys follow the REST resources. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/services';
import type {
  Destination,
  FleetConfig,
  GenerateScenarioRequest,
  OrdersImportRequest,
  OptimizeRequest,
  Product,
  Run,
} from '@/types/api';

export const keys = {
  products: ['products'] as const,
  destinations: ['destinations'] as const,
  scenarios: ['scenarios'] as const,
  orders: (id: string) => ['orders', id] as const,
  fleets: ['fleet'] as const,
  currentFleet: ['fleet', 'current'] as const,
  runs: ['results'] as const,
  run: (id: string) => ['results', id] as const,
  fuel: ['fuel-prices'] as const,
};

/** Fuel prices of Mataró: the backend reads the ministry at most every 15 minutes; refreshed every 5. */
export const useFuelPrices = () =>
  useQuery({ queryKey: keys.fuel, queryFn: api.fuel.prices, refetchInterval: 5 * 60_000, staleTime: 60_000 });

export const useProducts = () => useQuery({ queryKey: keys.products, queryFn: api.products.list });
export const useDestinations = () =>
  useQuery({ queryKey: keys.destinations, queryFn: api.destinations.list, staleTime: Infinity });
export const useScenarios = () => useQuery({ queryKey: keys.scenarios, queryFn: api.scenarios.list });
export const useOrders = (scenarioId: string | null) =>
  useQuery({
    queryKey: keys.orders(scenarioId ?? ''),
    queryFn: () => api.orders.list(scenarioId!),
    enabled: !!scenarioId,
  });
export const useFleets = () => useQuery({ queryKey: keys.fleets, queryFn: api.fleet.list });
export const useCurrentFleet = () => useQuery({ queryKey: keys.currentFleet, queryFn: api.fleet.current });
export const useRuns = () => useQuery({ queryKey: keys.runs, queryFn: api.results.list });

const isFinished = (status: string | undefined) => status === 'done' || status === 'failed';

/**
 * Polls GET /results/{run_id} every second while the run is queued or running (CU-05 progress bar).
 * A finished run never changes, so once it is done it is cached for good and never requested again:
 * opening Results, Map or Compare reuses the same data instead of calling the API.
 */
export const useRun = (runId: string | null) =>
  useQuery({
    queryKey: keys.run(runId ?? ''),
    queryFn: () => api.results.get(runId!),
    enabled: !!runId,
    staleTime: (query) => (isFinished(query.state.data?.status) ? Infinity : 0),
    gcTime: 30 * 60_000,
    refetchInterval: (query) => (isFinished(query.state.data?.status) ? false : 1000),
  });

export function useGenerateScenario() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (request: GenerateScenarioRequest) => api.scenarios.generate(request),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.scenarios }),
  });
}

/** Deleting a scenario deletes its orders and its runs: the run list and Compare are refreshed too. */
export function useRemoveScenario() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.scenarios.remove(id),
    onSuccess: (_, id) => {
      qc.removeQueries({ queryKey: keys.orders(id) });
      qc.removeQueries({
        queryKey: keys.runs,
        predicate: (query) => (query.state.data as { run?: { scenario_id?: string } } | undefined)?.run?.scenario_id === id,
      });
      // Out of the cached list at once too: a screen opened before the list is read again must not ask for them.
      qc.setQueryData<Run[]>(keys.runs, (runs) => runs?.filter((r) => r.scenario_id !== id));
      return Promise.all([
        qc.invalidateQueries({ queryKey: keys.scenarios }),
        qc.invalidateQueries({ queryKey: keys.runs, exact: true }),
      ]);
    },
  });
}

export function useImportProducts() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (rows: Product[]) => api.products.import(rows),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.products }),
  });
}

export function useImportDestinations() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (rows: Destination[]) => api.destinations.import(rows),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.destinations }),
  });
}

export function useImportOrders() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (request: OrdersImportRequest) => api.orders.import(request),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.scenarios }),
  });
}

export function useSaveFleet() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (config: Omit<FleetConfig, 'fleet_id'>) => api.fleet.save(config),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.fleets }),
  });
}

export function useStartOptimization() {
  return useMutation({ mutationFn: (request: OptimizeRequest) => api.optimize.start(request) });
}

export function useRemoveRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.results.remove(id),
    onSuccess: (_, id) => {
      // A finished run is cached for good (useRun): forget the deleted one, then refresh the list.
      qc.removeQueries({ queryKey: keys.run(id), exact: true });
      qc.setQueryData<Run[]>(keys.runs, (runs) => runs?.filter((r) => r.run_id !== id));
      return qc.invalidateQueries({ queryKey: keys.runs, exact: true });
    },
  });
}
