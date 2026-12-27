/**
 * URL-serialisable map state shared by MapLibre (2D) and CesiumJS (3D).
 * Pure functions: no engine imports.
 */
import { isCountryCode } from "./geo-context";
import { BANGLADESH_VIEW, type LngLat, type MapViewState, type ViewMode } from "./types";

export const DEFAULT_LAYER_IDS = ["admin-boundaries"] as const;

export interface MapUrlState {
  selectedCode: string | null;
  center: LngLat;
  zoom: number;
  bearing: number;
  pitch: number;
  viewMode: ViewMode;
  boundaryVersion: string | null;
  visibleLayers: string[];
}

const CODE_RE = /^[A-Za-z0-9_.-]{1,32}$/;
const VERSION_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;

function parseNumber(raw: string | null, fallback: number, min: number, max: number): number {
  if (raw == null || raw === "") return fallback;
  const n = Number(raw);
  if (!Number.isFinite(n) || n < min || n > max) return fallback;
  return n;
}

export function parseMapSearchParams(params: URLSearchParams): MapUrlState {
  const unit = params.get("unit");
  const lng = parseNumber(params.get("lng"), BANGLADESH_VIEW.center[0], -180, 180);
  const lat = parseNumber(params.get("lat"), BANGLADESH_VIEW.center[1], -90, 90);
  const zoom = parseNumber(params.get("z"), BANGLADESH_VIEW.zoom, 0, 16);
  const bearing = parseNumber(params.get("bearing"), 0, 0, 360);
  const pitch = parseNumber(params.get("pitch"), 0, 0, 85);
  const bv = params.get("bv");
  const modeRaw = params.get("mode");
  const layersRaw = params.get("layers");
  const visibleLayers = layersRaw
    ? layersRaw.split(",").map((s) => s.trim()).filter(Boolean)
    : [...DEFAULT_LAYER_IDS];
  // Country ISO3 (BGD) is national context, not an administrative unit selection.
  const selectedCode = unit && CODE_RE.test(unit) && !isCountryCode(unit) ? unit : null;
  return {
    selectedCode,
    center: [lng, lat],
    zoom,
    bearing,
    pitch,
    viewMode: modeRaw === "3d" ? "3d" : "2d",
    boundaryVersion: bv && VERSION_RE.test(bv) ? bv : null,
    visibleLayers,
  };
}

export function serializeMapSearchParams(state: MapUrlState, current?: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams(current ?? undefined);
  const setOrDelete = (key: string, value: string | null, skipDefault?: boolean) => {
    if (value == null || value === "" || skipDefault) next.delete(key);
    else next.set(key, value);
  };
  setOrDelete("unit", state.selectedCode);
  const defaultCenter =
    Math.abs(state.center[0] - BANGLADESH_VIEW.center[0]) < 0.01 &&
    Math.abs(state.center[1] - BANGLADESH_VIEW.center[1]) < 0.01 &&
    Math.abs(state.zoom - BANGLADESH_VIEW.zoom) < 0.05;
  setOrDelete("lng", defaultCenter ? null : state.center[0].toFixed(4));
  setOrDelete("lat", defaultCenter ? null : state.center[1].toFixed(4));
  setOrDelete("z", defaultCenter ? null : state.zoom.toFixed(2));
  setOrDelete("bearing", Math.abs(state.bearing) < 0.5 ? null : state.bearing.toFixed(1));
  setOrDelete("pitch", Math.abs(state.pitch) < 0.5 ? null : state.pitch.toFixed(1));
  setOrDelete("mode", state.viewMode === "3d" ? "3d" : null);
  setOrDelete("bv", state.boundaryVersion);
  const defaultLayers =
    state.visibleLayers.length === DEFAULT_LAYER_IDS.length &&
    DEFAULT_LAYER_IDS.every((id) => state.visibleLayers.includes(id));
  setOrDelete("layers", defaultLayers ? null : state.visibleLayers.join(","));
  return next;
}

export function viewStateFromUrl(state: MapUrlState): MapViewState {
  return {
    center: state.center,
    zoom: state.zoom,
    bearing: state.bearing,
    pitch: state.pitch,
  };
}

export function mapSearchEqual(a: URLSearchParams, b: URLSearchParams): boolean {
  return a.toString() === b.toString();
}
