/**
 * Route map (RF-11): Leaflet over a vector base map (BaseMap: OpenFreeMap, no API key). One color per route from Mataró,
 * destinations as small dots, and the trucks of the simulator when a clock is given.
 *
 * Performance: the map draws on a canvas (preferCanvas). Routes, destinations and the depot are a
 * memoized layer that only re-renders when the solution or the selection changes; the trucks are
 * Leaflet markers moved imperatively on every clock tick, with no React render per frame.
 */
import { memo, useEffect, useMemo, useRef } from 'react';
import { CircleMarker, MapContainer, Polyline, Tooltip, useMap } from 'react-leaflet';
import L, { type LatLngBoundsExpression, type LatLngExpression } from 'leaflet';
import { useI18n } from '@/i18n';
import { useUi } from '@/app/store';
import { ROUTING_ATTRIBUTION } from '@/lib/roads';
import { BaseMap } from './BaseMap';
import type { Destination } from '@/types/entities';
import { routeColor, truckStateAt, type SimClock, type Timeline } from '@/lib/simulation';

/** Mainland Spain, the delivery area: initial view until the routes are known. */
const SPAIN: LatLngBoundsExpression = [
  [36.0, -9.5],
  [43.8, 3.4],
];

/** Area the map can be panned to: mainland Spain with a generous margin around it. */
const MAX_BOUNDS: LatLngBoundsExpression = [
  [30.0, -20.0],
  [48.5, 12.0],
];

/**
 * Wheel zoom only after the map is clicked, and off again when the pointer leaves it, so scrolling the
 * page never gets stuck on the map. The +/- buttons, double click, pinch and keyboard always work.
 */
function WheelZoomOnFocus() {
  const map = useMap();
  useEffect(() => {
    const container = map.getContainer();
    const enable = () => map.scrollWheelZoom.enable();
    const disable = () => map.scrollWheelZoom.disable();
    map.on('click', enable);
    container.addEventListener('focus', enable);
    container.addEventListener('mouseleave', disable);
    container.addEventListener('blur', disable);
    return () => {
      map.off('click', enable);
      container.removeEventListener('focus', enable);
      container.removeEventListener('mouseleave', disable);
      container.removeEventListener('blur', disable);
    };
  }, [map]);
  return null;
}

function RoutingAttribution() {
  const map = useMap();
  useEffect(() => {
    map.attributionControl?.addAttribution(ROUTING_ATTRIBUTION);
    return () => void map.attributionControl?.removeAttribution(ROUTING_ATTRIBUTION);
  }, [map]);
  return null;
}

function FitBounds({ bounds }: { bounds: LatLngBoundsExpression }) {
  const map = useMap();
  useEffect(() => {
    map.fitBounds(bounds, { padding: [24, 24] });
  }, [map, bounds]);
  return null;
}

interface LayerProps {
  timelines: Timeline[];
  /** Routes whose road path could not be obtained: drawn dashed between stops, as an approximation. */
  failed?: ReadonlySet<string>;
  destinations: Destination[];
  selected: string | null;
  onSelect: (routeId: string | null) => void;
}

/** Routes, visited destinations and the depot. Re-renders only when its props change. */
const StaticLayers = memo(function StaticLayers({
  timelines,
  failed,
  destinations,
  selected,
  onSelect,
}: LayerProps) {
  const { t, f } = useI18n();
  const depot = destinations.find((d) => d.destination_id === 'D000');
  const casing = useUi((s) => s.theme) === 'dark' ? '#000000' : '#ffffff';
  // Each route is drawn only on its real road path; while that path is loading it is not drawn at all.
  // Routes whose road could not be obtained are drawn dashed between stops.
  const paths = useMemo(
    () =>
      timelines.flatMap((tl, i) => {
        const approximate = !tl.road && !!failed?.has(tl.route.route_id);
        if (!tl.road && !approximate) return [];
        const positions: LatLngExpression[] = tl.road
          ? tl.road.legs.flatMap((leg, k) => (k === 0 ? leg : leg.slice(1)))
          : tl.points.map((p) => [p.lat, p.lon]);
        return [{ tl, i, positions, approximate }];
      }),
    [timelines, failed],
  );
  const visited = useMemo(() => {
    const ids = new Set(timelines.flatMap((tl) => tl.stops.map((s) => s.destination_id)));
    return destinations.filter((d) => ids.has(d.destination_id) && d.latitude != null && d.longitude != null);
  }, [timelines, destinations]);

  return (
    <>
      {/* Outline first, under every route: keeps each line readable over roads, labels and other routes. */}
      {paths.map(({ tl, positions, approximate }) =>
        approximate ? null : (
          <Polyline
            key={`casing-${tl.route.route_id}`}
            positions={positions}
            interactive={false}
            pathOptions={{
              color: casing,
              weight: (selected === tl.route.route_id ? 5 : 3) + 3,
              opacity: selected !== null && selected !== tl.route.route_id ? 0.1 : 0.55,
              lineJoin: 'round',
              lineCap: 'round',
            }}
          />
        ),
      )}
      {paths.map(({ tl, i, positions, approximate }) => {
        const isSelected = selected === tl.route.route_id;
        const dimmed = selected !== null && !isSelected;
        return (
          <Polyline
            key={tl.route.route_id}
            positions={positions}
            pathOptions={{
              color: routeColor(i),
              weight: isSelected ? 5 : 3,
              opacity: dimmed ? 0.15 : 0.95,
              lineJoin: 'round',
              lineCap: 'round',
              dashArray: approximate ? '4 8' : undefined,
            }}
            eventHandlers={{ click: () => onSelect(isSelected ? null : tl.route.route_id) }}
          >
            <Tooltip sticky>
              {t('res.col.truck')} {tl.route.truck_number} · {f.km(tl.route.km)} · {tl.stops.length}{' '}
              {t('res.col.stops').toLowerCase()}
            </Tooltip>
          </Polyline>
        );
      })}
      {visited.map((d) => (
        <CircleMarker
          key={d.destination_id}
          center={[d.latitude!, d.longitude!]}
          radius={3.5}
          pathOptions={{ color: '#ffffff', weight: 1, fillColor: '#9fb4c8', fillOpacity: 0.9 }}
        >
          <Tooltip>{d.name}</Tooltip>
        </CircleMarker>
      ))}
      {depot?.latitude != null && depot.longitude != null && (
        <CircleMarker
          center={[depot.latitude, depot.longitude]}
          radius={9}
          pathOptions={{ color: '#ffffff', weight: 2, fillColor: '#3AA7FF', fillOpacity: 1 }}
        >
          <Tooltip permanent direction="right" offset={[10, 0]}>
            {t('res.depot')}
          </Tooltip>
        </CircleMarker>
      )}
    </>
  );
});

/** One Leaflet marker per truck, created once per solution and moved on every clock tick. */
function TruckLayer({
  timelines,
  clock,
  selected,
  onSelect,
}: {
  timelines: Timeline[];
  clock: SimClock;
  selected: string | null;
  onSelect: (routeId: string | null) => void;
}) {
  const map = useMap();
  const { t } = useI18n();
  const markers = useRef<L.CircleMarker[]>([]);
  const onSelectRef = useRef(onSelect);
  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  useEffect(() => {
    // The trucks get their own pane and canvas, so moving them never redraws the routes underneath.
    const pane = map.getPane('trucks') ?? map.createPane('trucks');
    pane.style.zIndex = '450';
    const renderer = L.canvas({ pane: 'trucks' });
    const layer = L.layerGroup().addTo(map);
    markers.current = timelines.map((tl, i) => {
      const marker = L.circleMarker([0, 0], {
        pane: 'trucks',
        renderer,
        radius: 6,
        color: '#ffffff',
        weight: 2,
        fillColor: routeColor(i),
        fillOpacity: 1,
      });
      marker.bindTooltip(`${t('res.col.truck')} ${tl.route.truck_number}`);
      marker.on('click', () => onSelectRef.current(tl.route.route_id));
      return marker;
    });
    const visible = new Array<boolean>(timelines.length).fill(false);
    const update = (time: number) => {
      timelines.forEach((tl, i) => {
        const state = truckStateAt(tl, time);
        const show = state.status === 'driving' || state.status === 'returning';
        const marker = markers.current[i];
        if (show) {
          marker.setLatLng([state.lat, state.lon]);
          if (!visible[i]) layer.addLayer(marker);
        } else if (visible[i]) {
          layer.removeLayer(marker);
        }
        visible[i] = show;
      });
    };
    update(clock.get());
    const unsubscribe = clock.subscribe(update);
    return () => {
      unsubscribe();
      layer.remove();
    };
  }, [map, timelines, clock, t]);

  useEffect(() => {
    timelines.forEach((tl, i) => markers.current[i]?.setRadius(selected === tl.route.route_id ? 8 : 6));
  }, [selected, timelines]);

  return null;
}

export function RouteMap({
  timelines,
  failed,
  destinations,
  selected,
  onSelect,
  clock,
  height = 520,
}: LayerProps & {
  /** Simulated clock; without one the trucks are hidden. */
  clock: SimClock | null;
  height?: number;
}) {
  const bounds = useMemo<LatLngBoundsExpression>(() => {
    const pts = timelines.flatMap((tl) => tl.points.map((p) => [p.lat, p.lon] as [number, number]));
    if (!pts.length) return SPAIN;
    const lats = pts.map((p) => p[0]);
    const lons = pts.map((p) => p[1]);
    return [
      [Math.min(...lats), Math.min(...lons)],
      [Math.max(...lats), Math.max(...lons)],
    ];
  }, [timelines]);

  return (
    <div
      className="overflow-hidden rounded-2xl border border-glass-edge shadow-[var(--glass-shadow)]"
      style={{ height }}
    >
      {/* The vector base map is sharp at any zoom, so zoom moves in half steps (smooth) down to street level. */}
      <MapContainer
        bounds={SPAIN}
        preferCanvas
        scrollWheelZoom={false}
        zoomSnap={0.5}
        zoomDelta={0.5}
        wheelPxPerZoomLevel={90}
        minZoom={4}
        maxZoom={18}
        maxBounds={MAX_BOUNDS}
        maxBoundsViscosity={0.8}
        className="h-full w-full"
        attributionControl
      >
        <BaseMap />
        <WheelZoomOnFocus />
        <FitBounds bounds={bounds} />
        <RoutingAttribution />
        <StaticLayers
          timelines={timelines}
          failed={failed}
          destinations={destinations}
          selected={selected}
          onSelect={onSelect}
        />
        {clock && <TruckLayer timelines={timelines} clock={clock} selected={selected} onSelect={onSelect} />}
      </MapContainer>
    </div>
  );
}
