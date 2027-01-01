/**
 * Administrative layers drawn one level at a time, coloured through feature state.
 * Changing the metric only changes feature state, so no tile is fetched or parsed again.
 */
import type maplibregl from "maplibre-gl";

import { ADMIN_SOURCE_LAYER } from "../map-style";
import { ADMIN_LEVELS, PARENT_LEVEL, type AdminMapLevel, type ThematicLayer } from "../types";

export type { ThematicLayer } from "../types";

export type AdminMap = Pick<
  maplibregl.Map,
  | "addImage"
  | "addLayer"
  | "addSource"
  | "getLayer"
  | "getSource"
  | "hasImage"
  | "removeFeatureState"
  | "setFeatureState"
  | "setFilter"
  | "setLayoutProperty"
>;

const NO_DATA_PATTERN = "admin-no-data";
const UNCERTAIN_PATTERN = "admin-uncertain";
const NEUTRAL_FILL: Record<AdminMapLevel, string> = {
  division: "#8fc9b0",
  district: "#e8f4ef",
  upazila: "#ffffff",
};

export const levelSource = (level: AdminMapLevel) => `admin-${level}`;
export const levelFillLayer = (level: AdminMapLevel) => `admin-${level}-fill`;
const layerId = (level: AdminMapLevel, part: string) => `admin-${level}-${part}`;

/** Parts shown for the current level, and the one shown for its parent. */
const LEVEL_PARTS = ["fill", "no-data", "uncertain", "line"] as const;
const PARENT_PART = "outline";

const idsOf = (...parts: string[]) => parts.flatMap((p) => ADMIN_LEVELS.map((l) => layerId(l, p)));
/** Drawing order, bottom to top. Overlays such as rivers go between the two groups. */
export const LEVEL_FILL_LAYERS = idsOf("fill", "no-data", "uncertain");
export const LEVEL_LINE_LAYERS = idsOf("line", PARENT_PART, "hover", "selected");

export function tileUrl(template: string): string {
  const path = template.startsWith("/") ? template : `/${template}`;
  const relative = `/api/v1${path}`;
  if (typeof window === "undefined") return relative;
  return `${window.location.origin}${relative}`;
}

/** An 8 px tile of diagonal stripes. `rising` sets the direction, so two hatches differ in shape. */
function stripes(rgba: readonly [number, number, number, number], width: number, rising: boolean) {
  const size = 8;
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const along = (rising ? x + y : x - y + size) % size;
      if (along < width) data.set(rgba, (y * size + x) * 4);
    }
  }
  return { width: size, height: size, data };
}

function ensurePatterns(map: AdminMap): void {
  if (!map.hasImage(NO_DATA_PATTERN)) {
    map.addImage(NO_DATA_PATTERN, stripes([100, 116, 139, 200], 1, true));
  }
  if (!map.hasImage(UNCERTAIN_PATTERN)) {
    map.addImage(UNCERTAIN_PATTERN, stripes([255, 255, 255, 235], 3, false));
  }
}

const state = (name: string) => ["feature-state", name];
const whenState = (name: string, on: number, off: number) =>
  ["case", ["boolean", state(name), false], on, off] as unknown as maplibregl.ExpressionSpecification;

/** Adds the source and layers of a level on first use, hidden until `showLevel`. */
export function ensureLevelSource(map: AdminMap, level: AdminMapLevel, template: string): void {
  const url = `${tileUrl(template)}?level=${level}`;
  const source = levelSource(level);
  const existing = map.getSource(source) as maplibregl.VectorTileSource | undefined;
  if (existing) {
    if (existing.tiles?.[0] !== url) existing.setTiles([url]);
    return;
  }
  ensurePatterns(map);
  map.addSource(source, { type: "vector", tiles: [url], minzoom: 0, maxzoom: 14, promoteId: "code" });

  const common = {
    source,
    "source-layer": ADMIN_SOURCE_LAYER,
    layout: { visibility: "none" as const },
  };
  const line = (part: string, color: string, width: number) =>
    map.addLayer({
      ...common,
      id: layerId(level, part),
      type: "line",
      paint: { "line-color": color, "line-width": width },
    });

  map.addLayer({
    ...common,
    id: levelFillLayer(level),
    type: "fill",
    paint: {
      "fill-color": [
        "coalesce",
        state("color"),
        NEUTRAL_FILL[level],
      ] as unknown as maplibregl.ExpressionSpecification,
      // Opaque when coloured, so the map shows the same colours as the legend.
      "fill-opacity": [
        "case",
        ["!=", state("color"), null],
        1,
        0.55,
      ] as unknown as maplibregl.ExpressionSpecification,
    },
  });
  // A pattern cannot depend on feature state, but the opacity of a pattern layer can.
  for (const [part, pattern, flag] of [
    ["no-data", NO_DATA_PATTERN, "noData"],
    ["uncertain", UNCERTAIN_PATTERN, "uncertain"],
  ] as const) {
    map.addLayer({
      ...common,
      id: layerId(level, part),
      type: "fill",
      paint: { "fill-pattern": pattern, "fill-opacity": whenState(flag, 1, 0) },
    });
  }
  line("line", "#00543e", level === "upazila" ? 0.5 : 0.9);
  line(PARENT_PART, "#003b2c", 1.8);
  line("hover", "#0f172a", 2.5);
  line("selected", "#0f172a", 4);
}

export function removeLevelSources(map: AdminMap & Pick<maplibregl.Map, "removeLayer" | "removeSource">) {
  for (const id of [...LEVEL_FILL_LAYERS, ...LEVEL_LINE_LAYERS]) if (map.getLayer(id)) map.removeLayer(id);
  for (const level of ADMIN_LEVELS) if (map.getSource(levelSource(level))) map.removeSource(levelSource(level));
}

export function showLevel(map: AdminMap, level: AdminMapLevel): void {
  const parent = PARENT_LEVEL[level];
  for (const each of ADMIN_LEVELS) {
    if (!map.getSource(levelSource(each))) continue;
    for (const part of LEVEL_PARTS) {
      map.setLayoutProperty(layerId(each, part), "visibility", each === level ? "visible" : "none");
    }
    map.setLayoutProperty(layerId(each, PARENT_PART), "visibility", each === parent ? "visible" : "none");
  }
}

/** Outlines the selected and hovered units in whichever loaded level holds them. */
export function markUnits(map: AdminMap, selected: string | null, hovered: string | null): void {
  for (const level of ADMIN_LEVELS) {
    if (!map.getSource(levelSource(level))) continue;
    for (const [part, code] of [
      ["selected", selected],
      ["hover", hovered],
    ] as const) {
      const id = layerId(level, part);
      map.setFilter(id, ["==", ["get", "code"], code ?? ""]);
      map.setLayoutProperty(id, "visibility", code ? "visible" : "none");
    }
  }
}

/** Replaces the colouring of a level. Units missing from the new data go back to neutral. */
export function applyThematic(map: AdminMap, level: AdminMapLevel, thematic: ThematicLayer | null): void {
  const source = levelSource(level);
  if (!map.getSource(source)) return;
  map.removeFeatureState({ source, sourceLayer: ADMIN_SOURCE_LAYER });
  if (!thematic) return;
  const noData = new Set(thematic.noDataCodes);
  const uncertain = new Set(thematic.uncertainCodes);
  for (const code of new Set([...Object.keys(thematic.colorByCode), ...noData])) {
    const color = thematic.colorByCode[code];
    map.setFeatureState(
      { source, sourceLayer: ADMIN_SOURCE_LAYER, id: code },
      { ...(color ? { color } : {}), noData: noData.has(code), uncertain: uncertain.has(code) },
    );
  }
}
