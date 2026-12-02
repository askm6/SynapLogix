import { describe, expect, it } from 'vitest';
import {
  cumulativeLengths,
  decodePolyline,
  encodePolyline,
  pointAlong,
  simplify,
  splitAtWaypoints,
  type LatLon,
} from './roads';
import { makeRoadPath, truckStateAt, type Timeline } from './simulation';

describe('road geometry', () => {
  it('decodes the reference polyline of the format specification', () => {
    expect(decodePolyline('_p~iF~ps|U_ulLnnqC_mqNvxq`@', 5)).toEqual([
      [38.5, -120.2],
      [40.7, -120.95],
      [43.252, -126.453],
    ]);
  });

  it('encodes and decodes back to the same points', () => {
    const path: LatLon[] = [
      [41.5381, 2.4447],
      [41.3874, 2.1686],
      [40.4168, -3.7038],
    ];
    expect(decodePolyline(encodePolyline(path, 5), 5)).toEqual(path);
  });

  it('splits a path into one leg per pair of waypoints, sharing the waypoint vertices', () => {
    const path: LatLon[] = [
      [0, 0],
      [0, 1],
      [0, 2],
      [0, 3],
      [0, 4],
    ];
    const legs = splitAtWaypoints(path, [
      [0, 0],
      [0, 2],
      [0, 4],
    ]);
    expect(legs).toEqual([
      [
        [0, 0],
        [0, 1],
        [0, 2],
      ],
      [
        [0, 2],
        [0, 3],
        [0, 4],
      ],
    ]);
  });

  it('places a point at a fraction of the length along the road, not on the straight line', () => {
    // An L-shaped road: 1 km east, then 1 km north. Halfway is the corner.
    const east = 1000 / 111_320;
    const path: LatLon[] = [
      [0, 0],
      [0, east],
      [east, east],
    ];
    const [lat, lon] = pointAlong(path, cumulativeLengths(path), 0.5);
    expect(lat).toBeCloseTo(0, 6);
    expect(lon).toBeCloseTo(east, 6);
  });

  it('simplifies straight stretches but keeps the corners', () => {
    const path: LatLon[] = [
      [0, 0],
      [0, 0.001],
      [0, 0.002],
      [0.002, 0.002],
    ];
    expect(simplify(path, 2)).toEqual([
      [0, 0],
      [0, 0.002],
      [0.002, 0.002],
    ]);
  });

  it('moves the simulated truck along its road leg', () => {
    const east = 1000 / 111_320;
    const timeline = {
      route: {},
      stops: [],
      points: [
        { t: 0, lat: 0, lon: 0, stop: null },
        { t: 100, lat: east, lon: east, stop: null },
      ],
      road: makeRoadPath([
        [
          [0, 0],
          [0, east],
          [east, east],
        ],
      ]),
    } as unknown as Timeline;
    const state = truckStateAt(timeline, 50);
    expect(state.lat).toBeCloseTo(0, 6);
    expect(state.lon).toBeCloseTo(east, 6);
  });
});

describe('loading road routes', () => {
  it('chains several trucks into one request and gives each truck its own legs', async () => {
    const { loadRoadRoutes } = await import('./roads');
    const depot: LatLon = [41.5381, 2.4447];
    const a: LatLon = [40.4168, -3.7038];
    const b: LatLon = [39.4699, -0.3763];
    const calls: string[] = [];
    // Fake OSRM: one leg per pair of consecutive waypoints, each a straight two-point step.
    const fetchMock = async (url: string) => {
      calls.push(url);
      const coords = url.split('/driving/')[1].split('?')[0].split(';').map((c) => c.split(',').map(Number));
      const legs = coords.slice(1).map((to, i) => ({
        distance: 1000 * (i + 1),
        steps: [{ geometry: encodePolyline([[coords[i][1], coords[i][0]], [to[1], to[0]]], 6) }],
      }));
      return new Response(JSON.stringify({ code: 'Ok', routes: [{ legs }] }));
    };
    const original = globalThis.fetch;
    globalThis.fetch = fetchMock as typeof fetch;
    try {
      const got = new Map<string, { legs: LatLon[][]; km: number }>();
      const failed = await loadRoadRoutes(
        [
          { key: 'T1', points: [depot, a, depot] },
          { key: 'T2', points: [depot, b, depot] },
        ],
        (key, route) => got.set(key, route),
      );
      expect(failed).toEqual([]);
      expect(calls).toHaveLength(1); // depot, a, depot, b, depot in one request
      expect(got.get('T1')!.legs.map((l) => [l[0], l[l.length - 1]])).toEqual([
        [depot, a],
        [a, depot],
      ]);
      expect(got.get('T2')!.legs.map((l) => [l[0], l[l.length - 1]])).toEqual([
        [depot, b],
        [b, depot],
      ]);
      expect(got.get('T2')!.km).toBe(7); // legs 3 and 4 of the chained route: 3 km + 4 km
    } finally {
      globalThis.fetch = original;
    }
  });
});
