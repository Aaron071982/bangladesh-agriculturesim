import type { ComponentType } from "react";

import type { MapEngineId, MapEngineProps } from "./types";

export interface MapEngineDefinition {
  id: MapEngineId;
  label: string;
  dimensions: "2d" | "3d";
  available: boolean;
  /** Lazily loads the adapter so heavy engines are code-split and never rendered on the server. */
  load: () => Promise<ComponentType<MapEngineProps>>;
}

/**
 * Registry of map engines. MapLibre is the 2D engine. CesiumJS is the 3D engine and is
 * loaded only when the user switches to 3D (dynamic import).
 */
export const MAP_ENGINES: Record<MapEngineId, MapEngineDefinition> = {
  placeholder: {
    id: "placeholder",
    label: "Placeholder (no map engine installed)",
    dimensions: "2d",
    available: true,
    load: () => import("./engines/PlaceholderEngine").then((m) => m.PlaceholderEngine),
  },
  maplibre: {
    id: "maplibre",
    label: "MapLibre GL JS (2D)",
    dimensions: "2d",
    available: true,
    load: () => import("./engines/MapLibreEngine").then((m) => m.MapLibreEngine),
  },
  cesium: {
    id: "cesium",
    label: "CesiumJS (3D)",
    dimensions: "3d",
    available: true,
    load: () => import("./engines/CesiumEngine").then((m) => m.CesiumEngine),
  },
};
