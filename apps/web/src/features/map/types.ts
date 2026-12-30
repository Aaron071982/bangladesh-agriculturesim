/**
 * Engine-agnostic map contracts. Pages describe *what* to show (layers, view state); a map
 * engine adapter (MapLibre for 2D, CesiumJS for 3D) decides *how*. Both engines reuse
 * MapViewState and MapSelection — do not encode MapLibre or Cesium types here.
 * Scientific values are never computed here — layers reference API endpoints only.
 */
import type { DataNature } from "@/lib/api/schemas";

export type MapEngineId = "placeholder" | "maplibre" | "cesium";

export type ViewMode = "2d" | "3d";

/** Longitude/latitude in degrees, EPSG:4326. */
export type LngLat = readonly [lng: number, lat: number];

/** [west, south, east, north] in EPSG:4326 degrees. */
export type LngLatBounds = readonly [west: number, south: number, east: number, north: number];

export interface MapViewState {
  center: LngLat;
  zoom: number;
  /** Degrees clockwise from north. */
  bearing: number;
  /** Degrees from nadir; only meaningful for 3D engines. */
  pitch: number;
  /** Optional Cesium ellipsoid height in metres. Approximate; see camera.ts. */
  heightMeters?: number | null;
}

export interface MapSelection {
  code: string;
  level?: "country" | "division" | "district" | "upazila" | string;
  parentCode?: string | null;
  name?: string;
}

export type TerrainSurface = "ellipsoid" | "preview" | "dem" | "restricted" | "missing";

export interface TerrainDescriptor {
  surface: TerrainSurface;
  /** Relative /api/v1 path to Cesium layer.json parent, when a tileset is published. */
  providerUrl?: string | null;
  attribution?: string | null;
  verticalDatum?: string | null;
  resolution?: string | null;
  coverage?: string | null;
  limitations?: string | null;
  isPreview?: boolean;
  version?: string | null;
}

export interface MapLayerLegendItem {
  label: string;
  value?: number;
  color?: string;
}

export interface MapLayerDescriptor {
  id: string;
  title: string;
  kind: "admin-boundaries" | "vector" | "raster" | "basemap";
  /** API path (relative to /api/v1) that returns GeoJSON or a tile URL template. */
  sourcePath: string;
  datasetSlug: string;
  dataNature: DataNature;
  isDemo: boolean;
  /** Unit of the mapped variable; required for any thematic (choropleth/raster) layer. */
  unit?: string;
  visible: boolean;
  opacity: number;
  attribution?: string | null;
  minZoom?: number;
  maxZoom?: number;
  legend?: MapLayerLegendItem[] | null;
  description?: string | null;
  version?: string | null;
  temporalLabel?: string | null;
  limitations?: string | null;
  availability?: "served" | "planned" | "restricted" | "unpublished";
}

export interface MapChoroplethStop {
  label: string;
  color: string;
}

export interface MapChoroplethSpec {
  metricId: string;
  metricLabel: string;
  unit: string;
  periodLabel: string;
  dataNature: DataNature;
  colorByCode: Record<string, string>;
  valueByCode: Record<string, number | null>;
  formattedByCode: Record<string, string>;
  stops: readonly MapChoroplethStop[];
  sourceNote: string;
}

export interface MapEngineProps {
  viewState: MapViewState;
  layers: readonly MapLayerDescriptor[];
  choropleth?: MapChoroplethSpec | null;
  selectedCode?: string | null;
  hoveredCode?: string | null;
  fitBounds?: LngLatBounds | null;
  resetSignal?: number;
  /** Display-only vertical scale. 1 is true scale. Never written into terrain tiles. */
  verticalExaggeration?: 1 | 2;
  terrain?: TerrainDescriptor | null;
  boundaryVersion?: string | null;
  onFeatureSelect?: (selection: MapSelection) => void;
  onFeatureHover?: (selection: MapSelection | null) => void;
  onViewStateChange?: (next: MapViewState) => void;
  onLoad?: () => void;
  onError?: (message: string) => void;
}

/** Approximate geographic centre of Bangladesh; used only to frame the initial view. */
export const BANGLADESH_VIEW: MapViewState = {
  center: [90.35, 23.68],
  zoom: 6,
  bearing: 0,
  pitch: 0,
};

export const BANGLADESH_BOUNDS: LngLatBounds = [88.0, 20.5, 92.8, 26.7];
