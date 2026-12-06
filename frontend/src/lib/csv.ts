/**
 * CSV export of a run (RF-14, CU-08). Same format as the input files: ";" separator and dot decimals,
 * so the numbers match what the interface shows (CA-07) and the files reopen in any tool.
 */
import type { RunDetail } from '@/types/api';
import type { Destination } from '@/types/entities';

type Cell = string | number | null | undefined;

export function toCsv(rows: Cell[][]): string {
  const escape = (value: Cell) => {
    const text = value == null ? '' : String(value);
    return /[;"\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  return rows.map((row) => row.map(escape).join(';')).join('\r\n') + '\r\n';
}

export function routesCsv(detail: RunDetail, destinations: Destination[]): string {
  const names = new Map(destinations.map((d) => [d.destination_id, d.name]));
  const routes = new Map(detail.routes.map((r) => [r.route_id, r]));
  const header = [
    'run_id',
    'route_id',
    'truck_number',
    'route_km',
    'route_duration_h',
    'route_units',
    'load_factor',
    'route_fuel_litres',
    'route_fuel_cost',
    'route_revenue',
    'departure_at',
    'return_at',
    'stop_order',
    'order_id',
    'destination_id',
    'destination_name',
    'estimated_arrival',
    'expiry_margin_h',
    'result_message',
    ...(detail.distance_source ? ['distance_provider', 'distance_profile'] : []),
  ];

  // Same order as the interface: by truck, then by stop.
  const ordered = [...detail.stops].sort(
    (a, b) =>
      routes.get(a.route_id)!.truck_number - routes.get(b.route_id)!.truck_number ||
      a.stop_order - b.stop_order,
  );
  const rows = ordered.map((s) => {
    const r = routes.get(s.route_id)!;
    return [
      detail.run.run_id,
      r.route_id,
      r.truck_number,
      r.km,
      r.duration_h,
      r.units,
      r.load_factor,
      r.fuel_litres,
      r.fuel_cost,
      r.revenue,
      r.departure_at,
      r.return_at,
      s.stop_order,
      s.order_id,
      s.destination_id,
      names.get(s.destination_id) ?? '',
      s.estimated_arrival,
      s.expiry_margin_h,
      detail.message ?? '',
      ...(detail.distance_source
        ? [detail.distance_source.provider, detail.distance_source.provider === 'osrm' ? 'car' : '']
        : []),
    ];
  });
  return toCsv([header, ...rows]);
}

export function kpisCsv(detail: RunDetail): string {
  const { run, kpis, fleet } = detail;
  const rows: Cell[][] = [
    ['metric', 'value'],
    ['run_id', run.run_id],
    ['scenario', detail.scenario_name],
    ['algorithm', run.algorithm],
    ['result_message', detail.message ?? ''],
    ['capacity_units', fleet.capacity_units],
    ['speed_kmh', fleet.speed_kmh],
    ['fuel_l_per_100km', fleet.fuel_l_per_100km],
    ['max_driving_hours', fleet.max_driving_hours],
    ['n_trucks', run.n_trucks],
    ['lower_bound', kpis?.lower_bound],
    ['total_km', run.total_km],
    ['fuel_price_eur_l', kpis?.fuel_price_eur_l],
    ['fuel_price_status', kpis?.fuel_price_status],
    ['fuel_litres', kpis?.fuel_litres],
    ['total_cost', run.total_cost],
    ['revenue', kpis?.revenue],
    ['lost_revenue', kpis?.lost_revenue],
    ['profit', kpis?.profit],
    ['total_hours', kpis?.total_hours],
    ['avg_load_factor', kpis?.avg_load_factor],
    ['avg_expiry_margin_h', kpis?.avg_expiry_margin_h],
    ['orders_served', kpis?.orders_served],
    ['orders_infeasible', kpis?.orders_infeasible],
    ['computation_time_s', run.computation_time_s],
  ];
  if (detail.distance_source) {
    for (const [field, value] of Object.entries(detail.distance_source)) {
      rows.push([`distance_${field}`, value]);
    }
  }
  for (const o of detail.infeasible) rows.push([`infeasible:${o.order_id}`, o.reason]);
  return toCsv(rows);
}

export function downloadText(filename: string, content: string): void {
  // The BOM lets Excel detect UTF-8 (accents in destination names).
  const blob = new Blob(['﻿', content], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
