/**
 * Route map (RF-11): Leaflet over a vector base map (BaseMap: OpenFreeMap, no API key). One color per route from Mataró,
 * destinations as small dots, and the trucks of the simulator when a clock is given.
 *
 * Performance: the map draws on a canvas (preferCanvas). Routes, destinations and the depot are a
 * memoized layer that only re-renders when the solution or the selection changes; the trucks are
 * Leaflet markers moved imperatively on every clock tick, with no React render per frame.
 */
import { memo, useEffect, useMemo, useRef } from 'react';
import { CircleMarker, MapContainer, Marker, Polyline, Tooltip, useMap } from 'react-leaflet';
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

function RoutingAttribution({ local }: { local: boolean }) {
  const map = useMap();
  const attribution = local
    ? '<a href="https://project-osrm.org/" target="_blank" rel="noreferrer">OSRM (local)</a>'
    : ROUTING_ATTRIBUTION;
  useEffect(() => {
    map.attributionControl?.addAttribution(attribution);
    return () => void map.attributionControl?.removeAttribution(attribution);
  }, [map, attribution]);
  return null;
}

function FitBounds({ bounds }: { bounds: LatLngBoundsExpression }) {
  const map = useMap();
  useEffect(() => {
    map.fitBounds(bounds, { padding: [24, 24] });
  }, [map, bounds]);
  return null;
}

/** The central depot in Mataró, marked with the company's app icon. */
const DEPOT_SIZE = 38;
const DEPOT_ICON = L.divIcon({
  className: 'depot-marker',
  html: `<img src="${import.meta.env.BASE_URL}brand/synaplogix-app-icon.png" alt="" draggable="false">`,
  iconSize: [DEPOT_SIZE, DEPOT_SIZE],
  iconAnchor: [DEPOT_SIZE / 2, DEPOT_SIZE / 2],
  tooltipAnchor: [DEPOT_SIZE / 2, 0],
});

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
        <Marker
          position={[depot.latitude, depot.longitude]}
          icon={DEPOT_ICON}
          keyboard={false}
          zIndexOffset={500}
        >
          <Tooltip permanent direction="right" offset={[6, 0]}>
            {t('res.depot')}
          </Tooltip>
        </Marker>
      )}
    </>
  );
});

/** Lucide's Truck icon (the one on the Fleet screen), drawn white on the marker's dark disc. */
const TRUCK_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
  'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/>' +
  '<path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/>' +
  '<circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/></svg>';

const TRUCK_SIZE = 26;

/**
 * Fleet-tracking style marker: a dark glass disc ringed in the route's color with the truck icon, an
 * arrow on the ring pointing where the truck is heading, and the truck number in a small chip.
 */
function truckIcon(color: string, truckNumber: number): L.DivIcon {
  return L.divIcon({
    className: 'truck-marker',
    html:
      `<span class="truck-marker__body" style="--route:${color}">` +
      '<span class="truck-marker__heading"><span class="truck-marker__arrow"></span></span>' +
      `<span class="truck-marker__disc">${TRUCK_SVG}</span>` +
      `<span class="truck-marker__num">${truckNumber}</span>` +
      '</span>',
    iconSize: [TRUCK_SIZE, TRUCK_SIZE],
    iconAnchor: [TRUCK_SIZE / 2, TRUCK_SIZE / 2],
    tooltipAnchor: [TRUCK_SIZE / 2 + 4, 0],
  });
}

/** Simulated time ahead (or behind) used to work out where a truck is heading. */
const HEADING_LOOKAHEAD_MS = 60_000;

/** Compass bearing in degrees (0 = north, clockwise) from one position to another. */
function bearing(from: { lat: number; lon: number }, to: { lat: number; lon: number }): number | null {
  const dy = to.lat - from.lat;
  const dx = (to.lon - from.lon) * Math.cos((from.lat * Math.PI) / 180);
  if (Math.abs(dx) < 1e-7 && Math.abs(dy) < 1e-7) return null;
  return (Math.atan2(dx, dy) * 180) / Math.PI;
}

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
  const markers = useRef<L.Marker[]>([]);
  const headings = useRef<number[]>([]);
  const selectedRef = useRef(selected);
  const onSelectRef = useRef(onSelect);
  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  /** Applies heading and selection to a marker's element (Leaflet rebuilds it every time it is added). */
  const decorate = useRef((i: number, routeId: string) => {
    const el = markers.current[i]?.getElement();
    if (!el) return;
    el.classList.toggle('is-selected', selectedRef.current === routeId);
    const heading = el.querySelector<HTMLElement>('.truck-marker__heading');
    if (heading) heading.style.transform = `rotate(${headings.current[i] ?? 0}deg)`;
  });

  useEffect(() => {
    // The trucks get their own pane above the routes; moving a marker only changes its CSS transform,
    // so the routes canvas underneath is never redrawn.
    const pane = map.getPane('trucks') ?? map.createPane('trucks');
    pane.style.zIndex = '640'; // above routes and markers (600), below tooltips (650)
    const layer = L.layerGroup().addTo(map);
    headings.current = timelines.map(() => 0);
    markers.current = timelines.map((tl, i) => {
      const marker = L.marker([0, 0], {
        pane: 'trucks',
        icon: truckIcon(routeColor(i), tl.route.truck_number),
        keyboard: false,
        riseOnHover: true,
      });
      marker.bindTooltip(`${t('res.col.truck')} ${tl.route.truck_number}`);
      marker.on('click', () => onSelectRef.current(tl.route.route_id));
      marker.on('add', () => decorate.current(i, tl.route.route_id));
      return marker;
    });
    const visible = new Array<boolean>(timelines.length).fill(false);
    const update = (time: number) => {
      timelines.forEach((tl, i) => {
        const state = truckStateAt(tl, time);
        const show = state.status === 'driving' || state.status === 'returning';
        const marker = markers.current[i];
        if (show) {
          // Heading: towards where the truck will be a minute later (or from where it was, at the very end).
          const ahead = truckStateAt(tl, time + HEADING_LOOKAHEAD_MS);
          const deg = bearing(state, ahead) ?? bearing(truckStateAt(tl, time - HEADING_LOOKAHEAD_MS), state);
          if (deg !== null) headings.current[i] = deg;
          marker.setLatLng([state.lat, state.lon]);
          if (!visible[i]) layer.addLayer(marker);
          else decorate.current(i, tl.route.route_id);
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
    selectedRef.current = selected;
    timelines.forEach((tl, i) => {
      markers.current[i]?.setZIndexOffset(selected === tl.route.route_id ? 1000 : 0);
      decorate.current(i, tl.route.route_id);
    });
  }, [selected, timelines]);

  return null;
}

export function RouteMap({
  timelines,
  failed,
  localRoads = false,
  destinations,
  selected,
  onSelect,
  clock,
  height = 520,
}: LayerProps & {
  /** Simulated clock; without one the trucks are hidden. */
  clock: SimClock | null;
  height?: number;
  localRoads?: boolean;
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
        {timelines.some((timeline) => timeline.road) && <RoutingAttribution local={localRoads} />}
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
