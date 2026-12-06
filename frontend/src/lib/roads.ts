/**
 * Road geometry of each truck route, so the map draws the real roads instead of straight lines.
 *
 * Source: OSRM car routing on OpenStreetMap data, on the public servers of FOSSGIS
 * (routing.openstreetmap.de) and, if it does not answer, the OSRM project; free and without an API key.
 * The routes of a run are chained into as few requests as possible and sent one at a time, and each leg
 * (depot → stop, stop → stop, stop → depot) is built from OSRM's own step geometry, so the simulator can
 * move each truck along the road. The solver's times and kilometres are not
 * changed: the road path is only used to draw the route and to place the truck along it.
 *
 * Results are kept in memory and in localStorage (simplified to 2 m, which is invisible even at street
 * level), so a route is fetched once per browser.
 */
import { z } from 'zod';
import { http } from '@/services/api/client';

export type LatLon = [number, number];

const OSRM_SERVERS = [
  'https://routing.openstreetmap.de/routed-car/route/v1/driving',
  'https://router.project-osrm.org/route/v1/driving',
];
const STORAGE_PREFIX = 'synaplogix.roads.v1:';

export const ROUTING_ATTRIBUTION =
  'Routes: <a href="https://project-osrm.org/" target="_blank" rel="noreferrer">OSRM</a> · ' +
  '<a href="https://routing.openstreetmap.de/" target="_blank" rel="noreferrer">FOSSGIS</a>';

// --- Encoded polyline (Google format) ----------------------------------------------------------------

export function decodePolyline(encoded: string, precision: number): LatLon[] {
  const factor = 10 ** precision;
  const points: LatLon[] = [];
  let index = 0;
  let lat = 0;
  let lon = 0;
  while (index < encoded.length) {
    for (const axis of [0, 1]) {
      let result = 0;
      let shift = 0;
      let byte: number;
      do {
        byte = encoded.charCodeAt(index++) - 63;
        result |= (byte & 0x1f) << shift;
        shift += 5;
      } while (byte >= 0x20);
      const delta = result & 1 ? ~(result >> 1) : result >> 1;
      if (axis === 0) lat += delta;
      else lon += delta;
    }
    points.push([lat / factor, lon / factor]);
  }
  return points;
}

export function encodePolyline(points: LatLon[], precision: number): string {
  const factor = 10 ** precision;
  let out = '';
  let prevLat = 0;
  let prevLon = 0;
  const encode = (value: number) => {
    let v = value < 0 ? ~(value << 1) : value << 1;
    while (v >= 0x20) {
      out += String.fromCharCode((0x20 | (v & 0x1f)) + 63);
      v >>= 5;
    }
    out += String.fromCharCode(v + 63);
  };
  for (const [la, lo] of points) {
    const lat = Math.round(la * factor);
    const lon = Math.round(lo * factor);
    encode(lat - prevLat);
    encode(lon - prevLon);
    prevLat = lat;
    prevLon = lon;
  }
  return out;
}

// --- Geometry helpers ----------------------------------------------------------------------------------

/** Distance in metres on a local flat projection (exact enough between two close points). */
function metres(a: LatLon, b: LatLon): number {
  const k = Math.cos(((a[0] + b[0]) / 2) * (Math.PI / 180));
  const dy = (b[0] - a[0]) * 111_320;
  const dx = (b[1] - a[1]) * 111_320 * k;
  return Math.hypot(dx, dy);
}

/** Distance in metres from p to the segment a-b, on a flat projection centred on a. */
function segmentDistance(p: LatLon, a: LatLon, b: LatLon): number {
  const k = Math.cos(a[0] * (Math.PI / 180)) * 111_320;
  const bx = (b[1] - a[1]) * k;
  const by = (b[0] - a[0]) * 111_320;
  const px = (p[1] - a[1]) * k;
  const py = (p[0] - a[0]) * 111_320;
  const len2 = bx * bx + by * by;
  const t = len2 > 0 ? Math.min(1, Math.max(0, (px * bx + py * by) / len2)) : 0;
  return Math.hypot(px - t * bx, py - t * by);
}

/** Douglas-Peucker simplification with a tolerance in metres. Keeps the first and last points. */
export function simplify(points: LatLon[], toleranceM: number): LatLon[] {
  if (points.length < 3) return points;
  const keep = new Uint8Array(points.length);
  keep[0] = keep[points.length - 1] = 1;
  const stack: [number, number][] = [[0, points.length - 1]];
  while (stack.length) {
    const [first, last] = stack.pop()!;
    let maxDist = 0;
    let index = -1;
    for (let i = first + 1; i < last; i++) {
      const d = segmentDistance(points[i], points[first], points[last]);
      if (d > maxDist) {
        maxDist = d;
        index = i;
      }
    }
    if (index !== -1 && maxDist > toleranceM) {
      keep[index] = 1;
      stack.push([first, index], [index, last]);
    }
  }
  return points.filter((_, i) => keep[i]);
}

/** Split a path at the points closest to each waypoint, in order: one path per leg between waypoints. */
export function splitAtWaypoints(path: LatLon[], waypoints: LatLon[]): LatLon[][] {
  const cuts: number[] = [];
  let from = 0;
  for (const w of waypoints) {
    let best = from;
    let bestD = Infinity;
    for (let i = from; i < path.length; i++) {
      const d = metres(path[i], w);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
      if (d === 0) break;
    }
    cuts.push(best);
    from = best;
  }
  const legs: LatLon[][] = [];
  for (let k = 0; k + 1 < cuts.length; k++) legs.push(path.slice(cuts[k], cuts[k + 1] + 1));
  return legs;
}

/** Cumulative length in metres at each vertex of a path. */
export function cumulativeLengths(path: LatLon[]): number[] {
  const out = [0];
  for (let i = 1; i < path.length; i++) out.push(out[i - 1] + metres(path[i - 1], path[i]));
  return out;
}

/** Point at a fraction (0 to 1) of a path's length. */
export function pointAlong(path: LatLon[], lengths: number[], fraction: number): LatLon {
  const total = lengths[lengths.length - 1];
  if (path.length === 1 || total === 0) return path[0];
  const target = Math.min(1, Math.max(0, fraction)) * total;
  let lo = 0;
  let hi = lengths.length - 1;
  while (lo < hi - 1) {
    const mid = (lo + hi) >> 1;
    if (lengths[mid] <= target) lo = mid;
    else hi = mid;
  }
  const span = lengths[hi] - lengths[lo];
  const k = span > 0 ? (target - lengths[lo]) / span : 0;
  return [path[lo][0] + (path[hi][0] - path[lo][0]) * k, path[lo][1] + (path[hi][1] - path[lo][1]) * k];
}

// --- Fetching and caching ------------------------------------------------------------------------------

export interface RoadRoute {
  /** One road path per leg: depot → stop 1, stop 1 → stop 2, …, last stop → depot. */
  legs: LatLon[][];
  /** Road distance in km according to OSRM. */
  km: number;
}

const memory = new Map<string, RoadRoute>();
/** Routes already being fetched: a second caller waits for the same request instead of sending another. */
const inFlight = new Map<string, Promise<RoadRoute | null>>();

function readStorage(key: string): RoadRoute | null {
  try {
    const raw = localStorage.getItem(STORAGE_PREFIX + key);
    if (!raw) return null;
    const { legs, km } = JSON.parse(raw) as { legs: string[]; km: number };
    return { legs: legs.map((leg) => decodePolyline(leg, 5)), km };
  } catch {
    return null;
  }
}

function writeStorage(key: string, route: RoadRoute) {
  try {
    const value = JSON.stringify({ legs: route.legs.map((leg) => encodePolyline(leg, 5)), km: route.km });
    localStorage.setItem(STORAGE_PREFIX + key, value);
  } catch {
    // Storage full or blocked: the route stays cached in memory for this session.
  }
}

/** Cached road route, if this sequence of places was already fetched in this browser. */
export function cachedRoadRoute(key: string): RoadRoute | null {
  const cached = memory.get(key) ?? readStorage(key);
  if (cached) memory.set(key, cached);
  return cached;
}

// Public servers ask for gentle use: one request at a time, several routes per request, and a pause
// when they answer 429. The second server is only used when the first one does not answer.
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
let chain: Promise<unknown> = Promise.resolve();
function oneAtATime<T>(task: () => Promise<T>): Promise<T> {
  const run = chain.then(task, task);
  chain = run.catch(() => undefined);
  return run;
}

interface OsrmLeg {
  distance: number;
  steps: { geometry: string }[];
}

async function fetchLegs(points: LatLon[]): Promise<OsrmLeg[]> {
  const coords = points.map(([lat, lon]) => `${lon.toFixed(5)},${lat.toFixed(5)}`).join(';');
  const query = 'overview=false&steps=true&geometries=polyline6&continue_straight=false';
  let lastError: unknown = null;
  for (const server of OSRM_SERVERS) {
    for (let attempt = 0; attempt < 4; attempt++) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 12_000);
      try {
        const response = await fetch(`${server}/${coords}?${query}`, { signal: controller.signal });
        if (response.status === 429 || response.status >= 500) {
          lastError = new Error(`OSRM ${response.status}`);
          await sleep(2000 * 2 ** attempt);
          continue;
        }
        const body = (await response.json()) as { code: string; routes?: { legs: OsrmLeg[] }[] };
        if (body.code !== 'Ok' || !body.routes?.length) throw new Error(`OSRM ${body.code}`);
        return body.routes[0].legs;
      } catch (error) {
        lastError = error;
        // No answer at all (network, timeout): try the next server instead of insisting.
        if (error instanceof TypeError || (error as Error).name === 'AbortError') break;
        throw error;
      } finally {
        clearTimeout(timer);
      }
    }
  }
  throw lastError ?? new Error('OSRM unavailable');
}

/** Road path of one OSRM leg: its steps' geometries joined, simplified to 2 m. */
function legPath(leg: OsrmLeg): LatLon[] {
  const path: LatLon[] = [];
  for (const step of leg.steps) {
    const points = decodePolyline(step.geometry, 6);
    path.push(...(path.length ? points.slice(1) : points));
  }
  return simplify(path, 2);
}

export interface RoadRequest {
  /** Places in driving order, e.g. "D000>D026>D014>D000". */
  key: string;
  points: LatLon[];
}

const MAX_WAYPOINTS = 50;
const localLegsSchema = z.array(
  z.object({
    distance: z.number().nonnegative(),
    steps: z.array(z.object({ geometry: z.string().min(1) })).min(1),
  }),
);

async function fetchLocalLegs(points: LatLon[]): Promise<OsrmLeg[]> {
  const legs: OsrmLeg[] = [];
  for (let first = 0; first < points.length - 1; first += MAX_WAYPOINTS - 1) {
    const chunk = points.slice(first, first + MAX_WAYPOINTS);
    const batch = await http.post('/map/osrm-route', localLegsSchema, { points: chunk }, 35_000);
    if (batch.length !== chunk.length - 1) throw new Error('Invalid local OSRM leg count');
    legs.push(...batch);
  }
  return legs;
}

/**
 * Road routes for many trucks. Cached routes are returned at once; the rest are chained into as few
 * requests as possible (a route ends at the depot where the next one starts, so the legs of every truck
 * come out of one OSRM route). `onRoute` is called as routes become known; the promise resolves with the
 * keys that could not be obtained.
 */
export async function loadRoadRoutes(
  requests: RoadRequest[],
  onRoute: (key: string, route: RoadRoute) => void,
  local = false,
): Promise<string[]> {
  const missing: RoadRequest[] = [];
  const waiting: Promise<void>[] = [];
  const failed: string[] = [];
  const seen = new Set<string>();
  for (const request of requests) {
    if (seen.has(request.key)) continue;
    seen.add(request.key);
    const cached = local ? null : cachedRoadRoute(request.key);
    const pending = local ? undefined : inFlight.get(request.key);
    if (cached) onRoute(request.key, cached);
    else if (pending)
      waiting.push(
        pending.then((route) => (route ? onRoute(request.key, route) : void failed.push(request.key))),
      );
    else if (request.points.length > 1) missing.push(request);
  }

  // Group routes into batches: one list of waypoints and, per route, where its legs start.
  const batches: { points: LatLon[]; routes: { request: RoadRequest; firstLeg: number }[] }[] = [];
  for (const request of missing) {
    let batch = batches[batches.length - 1];
    if (!batch || local || batch.points.length + request.points.length > MAX_WAYPOINTS) {
      batch = { points: [], routes: [] };
      batches.push(batch);
    }
    const last = batch.points[batch.points.length - 1];
    const joins = last && last[0] === request.points[0][0] && last[1] === request.points[0][1];
    // Same place where the previous route ended: share it. Otherwise the leg in between is skipped.
    const firstLeg = joins ? batch.points.length - 1 : batch.points.length;
    batch.points.push(...(joins ? request.points.slice(1) : request.points));
    batch.routes.push({ request, firstLeg });
  }

  const results = batches.map((batch) => {
    const fetched = oneAtATime(() => (local ? fetchLocalLegs(batch.points) : fetchLegs(batch.points))).then(
      (legs) => {
        const routes = new Map<string, RoadRoute>();
        for (const { request, firstLeg } of batch.routes) {
          const own = legs.slice(firstLeg, firstLeg + request.points.length - 1);
          const route: RoadRoute = {
            legs: own.map(legPath),
            km: own.reduce((sum, leg) => sum + leg.distance, 0) / 1000,
          };
          if (!local) {
            memory.set(request.key, route);
            writeStorage(request.key, route);
          }
          routes.set(request.key, route);
        }
        return routes;
      },
    ).catch(() => new Map<string, RoadRoute>());
    for (const { request } of local ? [] : batch.routes) {
      const one = fetched.then((routes) => routes.get(request.key) ?? null);
      inFlight.set(request.key, one);
      void one.finally(() => inFlight.delete(request.key));
    }
    return fetched.then((routes) => {
      for (const { request } of batch.routes) {
        const route = routes.get(request.key);
        if (route) onRoute(request.key, route);
        else failed.push(request.key);
      }
    });
  });
  await Promise.all([...results, ...waiting]);
  return failed;
}
