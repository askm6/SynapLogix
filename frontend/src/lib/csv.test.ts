import { describe, expect, it } from 'vitest';
import { runDetailSchema } from '@/services/api/schemas';
import fixture from './__fixtures__/run-detail.json';
import { kpisCsv, routesCsv } from './csv';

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

describe('CSV result messages', () => {
  it('exports road distance provenance from the API contract', () => {
    const result = runDetailSchema.parse({
      ...detail,
      distance_source: {
        provider: 'osrm',
        profile: 'car',
        data_origin: 'local_osrm',
        matrix_sha256: 'abc',
        snap_limit_m: 100,
        max_displacement_m: 17.8,
        data_version: null,
      },
    });
    expect(routesCsv(result, [])).toContain('distance_provider;distance_profile');
    expect(routesCsv(result, [])).toContain(';osrm;car\r\n');
    expect(kpisCsv(result)).toContain('distance_matrix_sha256;abc\r\n');
  });

  it.each([
    'approximate_distances',
    'fallback_reference',
    undefined,
  ])('preserves the result message: %s', (message) => {
    const result = runDetailSchema.parse({
      ...detail,
      message,
    });
    const expected = message ?? '';

    const [header, ...rows] = routesCsv(result, [])
      .trimEnd()
      .split('\r\n');

    const column = header.split(';').indexOf('result_message');

    expect(column).toBeGreaterThanOrEqual(0);
    expect(rows).toHaveLength(detail.stops.length);

    for (const row of rows) {
      expect(row.split(';')[column]).toBe(expected);
    }

    expect(kpisCsv(result)).toContain(
      `result_message;${expected}\r\n`,
    );
  });
});
