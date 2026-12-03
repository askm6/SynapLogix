import { describe, expect, it } from 'vitest';
import { runDetailSchema } from '@/services/api/schemas';
import fixture from './__fixtures__/run-detail.json';
import { routesCsv } from './csv';

const detail = runDetailSchema.parse(fixture);

function exportedRows() {
  const csv = routesCsv(detail, []);
  const [header, ...rows] = csv.trimEnd().split('\r\n');
  const columns = header.split(';');

  return rows.map((row) =>
    Object.fromEntries(
      row.split(';').map((value, index) => [columns[index], value]),
    ),
  );
}

describe('route CSV export', () => {
  it('preserves route identifiers and the five served orders', () => {
    const rows = exportedRows();

    expect(rows).toHaveLength(5);
    expect(new Set(rows.map((row) => row.route_id))).toEqual(
      new Set(['RUN0004-R001', 'RUN0004-R002']),
    );
    expect(new Set(rows.map((row) => row.order_id)).size).toBe(5);
  });

  it('preserves departure and return dates for each route', () => {
    for (const row of exportedRows()) {
      const route = detail.routes.find(
        (item) => item.route_id === row.route_id,
      );

      expect(route).toBeDefined();
      expect(row.departure_at).toBe(route!.departure_at);
      expect(row.return_at).toBe(route!.return_at);
    }
  });

  it('orders stops within each route', () => {
    const rows = exportedRows();

    expect(
      rows
        .filter((row) => row.route_id === 'RUN0004-R001')
        .map((row) => row.stop_order),
    ).toEqual(['1', '2']);

    expect(
      rows
        .filter((row) => row.route_id === 'RUN0004-R002')
        .map((row) => row.stop_order),
    ).toEqual(['1', '2', '3']);
  });
});