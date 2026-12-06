/**
 * Adds the real road path to each timeline: from the API when it sends `geometry` (OSRM on the server),
 * otherwise from the public OSRM servers (lib/roads.ts). Routes arrive in batches; the map shows each
 * one as soon as its road is known.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { loadRoadRoutes, splitAtWaypoints, type LatLon, type RoadRequest } from '@/lib/roads';
import { makeRoadPath, routeKey, type RoadPath, type Timeline } from '@/lib/simulation';

export interface RoadTimelines {
  timelines: Timeline[];
  /** Routes whose road path is known. */
  ready: number;
  /** Routes whose road path could not be obtained (no network, service down). */
  failed: ReadonlySet<string>;
  total: number;
  /** Tries again the routes that failed. */
  retry: () => void;
}

export function useRoadTimelines(timelines: Timeline[], enabled = true): RoadTimelines {
  const [roads, setRoads] = useState<Map<string, RoadPath>>(new Map());
  const [failed, setFailed] = useState<Set<string>>(new Set());
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    let pending = new Map<string, RoadPath>();
    let flush: ReturnType<typeof setTimeout> | null = null;
    // Group the updates of routes that arrive close together into one render.
    const publish = (id: string, road: RoadPath) => {
      pending.set(id, road);
      flush ??= setTimeout(() => {
        const batch = pending;
        pending = new Map();
        flush = null;
        setRoads((prev) => new Map([...prev, ...batch]));
      }, 150);
    };
    const requests: RoadRequest[] = [];
    const idsByKey = new Map<string, string[]>();
    for (const tl of timelines) {
      const id = tl.route.route_id;
      const points: LatLon[] = tl.points.map((p) => [p.lat, p.lon]);
      if (tl.route.geometry?.length) {
        publish(id, makeRoadPath(splitAtWaypoints(tl.route.geometry, points)));
        continue;
      }
      const key = routeKey(tl);
      idsByKey.set(key, [...(idsByKey.get(key) ?? []), id]);
      requests.push({ key, points });
    }
    // No abort: requests already sent still fill the cache for the next visit; results are just ignored.
    void loadRoadRoutes(requests, (key, route) => {
      if (controller.signal.aborted) return;
      for (const id of idsByKey.get(key) ?? []) publish(id, makeRoadPath(route.legs));
    }).then((failedKeys) => {
      if (controller.signal.aborted || !failedKeys.length) return;
      const ids = failedKeys.flatMap((key) => idsByKey.get(key) ?? []);
      setFailed((prev) => new Set([...prev, ...ids]));
    });
    return () => {
      controller.abort();
      if (flush) clearTimeout(flush);
    };
  }, [timelines, attempt, enabled]);

  const enriched = useMemo(
    () => (enabled ? timelines.map((tl) => ({ ...tl, road: roads.get(tl.route.route_id) })) : timelines),
    [timelines, roads, enabled],
  );
  const ready = enriched.filter((tl) => tl.road).length;
  const retry = useCallback(() => {
    setFailed(new Set());
    setAttempt((n) => n + 1);
  }, []);
  return { timelines: enriched, ready, failed, total: timelines.length, retry };
}
