import type { MapViewState } from "./types";

/**
 * Approximate conversion between MapLibre zoom and Cesium camera height.
 * These formulae are a Web-Mercator analogue, not an exact Cesium camera model.
 * Pitch, terrain, and the WGS84 ellipsoid change the real camera height.
 */
const EARTH_CIRCUMFERENCE_M = 40_075_016.68557849;

export function zoomToCameraHeight(zoom: number, latitudeDeg: number): number {
  const lat = (latitudeDeg * Math.PI) / 180;
  return (EARTH_CIRCUMFERENCE_M * Math.cos(lat)) / 2 ** zoom;
}

export function cameraHeightToZoom(heightM: number, latitudeDeg: number): number {
  const lat = (latitudeDeg * Math.PI) / 180;
  const denom = EARTH_CIRCUMFERENCE_M * Math.cos(lat);
  if (!(heightM > 0) || !(denom > 0)) return 0;
  return Math.log2(denom / heightM);
}

/** MapLibre pitch 0 = nadir. Cesium pitch 0 = horizon, −90 = nadir. */
export function maplibrePitchToCesiumDegrees(pitch: number): number {
  return pitch - 90;
}

/**
 * Oblique view used when a district intersects published terrain and the URL
 * has not already chosen a 3D pitch. The camera sits south of `target`, looking
 * north. Pitch is MapLibre degrees from nadir. Height is the camera altitude.
 * Vertical scale is unchanged: this only moves the camera.
 */
export function terrainObliqueView(targetLon: number, targetLat: number): MapViewState {
  const camLat = targetLat - 0.07;
  const heightMeters = 8_000;
  return {
    center: [targetLon, camLat],
    zoom: cameraHeightToZoom(heightMeters, camLat),
    bearing: 0,
    pitch: 48,
    heightMeters,
  };
}

export function cesiumPitchToMaplibreDegrees(cesiumPitchDeg: number): number {
  return cesiumPitchDeg + 90;
}
