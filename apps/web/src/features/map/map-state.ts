/**
 * URL-serialisable map state shared by MapLibre (2D) and CesiumJS (3D).
 * Pure functions: no engine imports.
 */
import { isCountryCode } from "./geo-context";
import type { ClassifyMethod } from "./choropleth";
import { ADMIN_LEVELS, BANGLADESH_VIEW, type AdminMapLevel, type LngLat, type MapViewState, type ViewMode } from "./types";

export const DEFAULT_LAYER_IDS = ["admin-boundaries"] as const;

/** Value of `metric` for a map without colours. A missing `metric` means the default one. */
export const NO_METRIC = "none";
export const MAX_PINS = 3;

/** How the map is coloured and what is compared. Null means the default. */
export interface MapSettings {
  metric: string | null;
  period: string | null;
  /** null: the level follows the zoom. */
  level: AdminMapLevel | null;
  classMethod: ClassifyMethod;
  pins: string[];
}

export const DEFAULT_SETTINGS: MapSettings = {
  metric: null,
  period: null,
  level: null,
  classMethod: "quantile",
  pins: [],
};

/** Adds or removes a compared unit. Null when there is no room for another. */
export function togglePin(pins: string[], code: string): string[] | null {
  if (pins.includes(code)) return pins.filter((pin) => pin !== code);
  return pins.length < MAX_PINS ? [...pins, code] : null;
}

export interface MapUrlState extends Partial<MapSettings> {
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
const METRIC_RE = /^[a-z0-9_]{1,64}$/;
const PERIOD_RE = /^[A-Za-z0-9-]{1,32}$/;
const VERSION_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;

function parseNumber(raw: string | null, fallback: number, min: number, max: number): number {
  if (raw == null || raw === "") return fallback;
  const n = Number(raw);
  if (!Number.isFinite(n) || n < min || n > max) return fallback;
  return n;
}

export function parseMapSettings(params: URLSearchParams): MapSettings {
  const metric = params.get("metric");
  const period = params.get("period");
  const pins = (params.get("pin") ?? "").split(",").filter((code) => CODE_RE.test(code));
  return {
    metric: metric && METRIC_RE.test(metric) ? metric : null,
    period: period && PERIOD_RE.test(period) ? period : null,
    level: ADMIN_LEVELS.find((level) => level === params.get("level")) ?? null,
    classMethod: params.get("cls") === "equal" ? "equal" : "quantile",
    pins: [...new Set(pins)].slice(0, MAX_PINS),
  };
}

export function parseMapSearchParams(params: URLSearchParams): MapUrlState & MapSettings {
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
    ...parseMapSettings(params),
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
  setOrDelete("metric", state.metric ?? null);
  setOrDelete("period", state.period ?? null);
  setOrDelete("level", state.level ?? null);
  setOrDelete("cls", state.classMethod === "equal" ? "equal" : null);
  setOrDelete("pin", state.pins?.join(",") || null);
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
