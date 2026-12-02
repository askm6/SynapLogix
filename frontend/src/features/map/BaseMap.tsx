/**
 * Base map under the routes: OpenFreeMap vector tiles drawn by MapLibre GL inside Leaflet.
 *
 * Vector tiles are rendered by the GPU at the screen's real resolution, so roads, borders and labels stay
 * sharp at every zoom level, at fractional zooms and on high-DPI screens, unlike 256 px raster images. The
 * service is free and needs no API key (requirement of the brief). Each theme has its own style (Positron on
 * light, Dark on dark) instead of inverting light tiles with a CSS filter. Place names follow the app's language.
 *
 * Without WebGL, or if the style cannot be loaded, the map falls back to OpenStreetMap raster tiles.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { TileLayer, useMap } from 'react-leaflet';
import L from 'leaflet';
import type { Map as GlMap } from 'maplibre-gl';
import '@maplibre/maplibre-gl-leaflet';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useUi, type Language } from '@/app/store';

const STYLES = {
  light: 'https://tiles.openfreemap.org/styles/positron',
  dark: 'https://tiles.openfreemap.org/styles/dark',
} as const;

const ATTRIBUTION =
  '<a href="https://openfreemap.org" target="_blank" rel="noreferrer">OpenFreeMap</a> ' +
  '&copy; <a href="https://www.openmaptiles.org/" target="_blank" rel="noreferrer">OpenMapTiles</a> ' +
  'Data from <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>';

function hasWebGL(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return !!(canvas.getContext('webgl2') ?? canvas.getContext('webgl'));
  } catch {
    return false;
  }
}

/**
 * Show place names in the interface language: the Spanish (or English) name from OpenStreetMap when it
 * exists, otherwise the local name. The styles label in English by default ("Castile and Leon").
 */
function applyLanguage(glMap: GlMap, language: Language) {
  const name = ['coalesce', ['get', `name:${language}`], ['get', 'name:latin'], ['get', 'name']];
  for (const layer of glMap.getStyle()?.layers ?? []) {
    if (layer.type !== 'symbol') continue;
    const field = glMap.getLayoutProperty(layer.id, 'text-field');
    // Only labels built from names; road numbers ("ref") and house numbers keep their own fields.
    if (field && JSON.stringify(field).includes('"name'))
      glMap.setLayoutProperty(layer.id, 'text-field', name);
  }
}

function VectorBaseMap({ onError }: { onError: () => void }) {
  const map = useMap();
  const theme = useUi((s) => s.theme);
  const language = useUi((s) => s.language);
  const layer = useRef<L.MaplibreGL | null>(null);
  const applied = useRef<string | null>(null);

  useEffect(() => {
    const style = STYLES[useUi.getState().theme];
    const gl = L.maplibreGL({ style, attributionControl: false });
    gl.addTo(map);
    layer.current = gl;
    applied.current = style;
    map.attributionControl?.addAttribution(ATTRIBUTION);
    // If the first style never loads (no network, service down) the map would stay empty: use raster tiles.
    // Later errors (one missing tile) are only logged.
    let loaded = false;
    gl.getMaplibreMap().once('load', () => (loaded = true));
    // Every style load (first one and theme switches) gets the names in the current language.
    gl.getMaplibreMap().on('style.load', () => applyLanguage(gl.getMaplibreMap(), useUi.getState().language));
    gl.getMaplibreMap().on('error', (e) => {
      console.warn('Base map:', e.error?.message ?? e);
      if (!loaded) onError();
    });
    return () => {
      map.attributionControl?.removeAttribution(ATTRIBUTION);
      gl.remove();
      layer.current = null;
    };
  }, [map, onError]);

  // Switching theme swaps the style in place: the map keeps its position and the routes stay on top.
  useEffect(() => {
    const style = STYLES[theme];
    if (layer.current && applied.current !== style) {
      layer.current.getMaplibreMap().setStyle(style);
      applied.current = style;
    }
  }, [theme]);

  useEffect(() => {
    const glMap = layer.current?.getMaplibreMap();
    if (glMap?.isStyleLoaded()) applyLanguage(glMap, language);
  }, [language]);

  return null;
}

export function BaseMap() {
  const [vector, setVector] = useState(hasWebGL);
  const switchToRaster = useCallback(() => setVector(false), []);
  if (vector) return <VectorBaseMap onError={switchToRaster} />;
  return (
    <TileLayer
      className="sl-osm-raster"
      attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
      url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      maxZoom={19}
    />
  );
}
