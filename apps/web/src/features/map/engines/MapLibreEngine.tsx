"use client";

import { useEffect, useLayoutEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Protocol } from "pmtiles";

import { ADMIN_SOURCE_ID, ADMIN_SOURCE_LAYER, NEUTRAL_MAP_STYLE } from "../map-style";
import { BANGLADESH_VIEW, type MapChoroplethSpec, type MapEngineProps, type MapSelection } from "../types";

const FILL_LAYER = "admin-fill";
const LINE_LAYER = "admin-line";
const HOVER_LAYER = "admin-hover";
const SELECTED_LAYER = "admin-selected";

const BASEMAP_SUBLAYERS = [
  "basemap-earth",
  "basemap-landuse",
  "basemap-water",
  "basemap-roads",
  "basemap-boundaries",
] as const;

const DEFAULT_FILL_COLOR: maplibregl.ExpressionSpecification = [
  "match",
  ["get", "level"],
  "country",
  "#cfe2d7",
  "division",
  "#9ec4b0",
  "district",
  "#e2ede6",
  "upazila",
  "#f4f0e6",
  "#dcd6c7",
];

const DEFAULT_FILL_OPACITY: maplibregl.ExpressionSpecification = [
  "match",
  ["get", "level"],
  "country",
  0.35,
  "division",
  0.45,
  "district",
  0.62,
  "upazila",
  0.28,
  0.5,
];

let pmtilesProtocolRegistered = false;
function ensurePmtilesProtocol(): void {
  if (pmtilesProtocolRegistered || typeof window === "undefined") return;
  const protocol = new Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);
  pmtilesProtocolRegistered = true;
}

/** Bottom → top among data layers so admin outlines stay interactive over overlays. */
const LAYER_STACK = [
  ...BASEMAP_SUBLAYERS,
  "land-cover-overlay",
  "rivers-overlay",
  FILL_LAYER,
  LINE_LAYER,
  HOVER_LAYER,
  SELECTED_LAYER,
] as const;

function tileUrl(template: string): string {
  const path = template.startsWith("/") ? template : `/${template}`;
  const relative = `/api/v1${path}`;
  if (typeof window === "undefined") return relative;
  return `${window.location.origin}${relative}`;
}

function featureSelection(feature: maplibregl.MapGeoJSONFeature): MapSelection | null {
  const props = feature.properties ?? {};
  const code = typeof props.code === "string" ? props.code : null;
  if (!code) return null;
  return {
    code,
    level: typeof props.level === "string" ? props.level : undefined,
    parentCode: typeof props.parent_code === "string" ? props.parent_code : null,
    name: typeof props.name_en === "string" ? props.name_en : undefined,
  };
}

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function syncLayerOrder(map: maplibregl.Map): void {
  for (const id of LAYER_STACK) {
    if (map.getLayer(id)) map.moveLayer(id);
  }
}

function resizeMap(map: maplibregl.Map): void {
  try {
    map.resize();
  } catch {
    // Map may be mid-remove during engine switches.
  }
}

function applyChoroplethPaint(map: maplibregl.Map, choropleth: MapChoroplethSpec | null | undefined): void {
  if (!map.getLayer(FILL_LAYER)) return;
  if (!choropleth) {
    map.setPaintProperty(FILL_LAYER, "fill-color", DEFAULT_FILL_COLOR);
    map.setPaintProperty(FILL_LAYER, "fill-opacity", DEFAULT_FILL_OPACITY);
    return;
  }
  const entries = Object.entries(choropleth.colorByCode);
  if (entries.length === 0) {
    map.setPaintProperty(FILL_LAYER, "fill-color", "#e8e3d7");
    map.setPaintProperty(FILL_LAYER, "fill-opacity", 0.72);
    return;
  }
  const fallback = choropleth.metricId === "alerts" ? "#e8e3d7" : "#dcd6c7";
  const expr: (string | string[])[] = ["match", ["get", "code"]];
  for (const [code, color] of entries) {
    expr.push(code, color);
  }
  expr.push(fallback);
  map.setPaintProperty(FILL_LAYER, "fill-color", expr);
  map.setPaintProperty(FILL_LAYER, "fill-opacity", 0.82);
}

export function MapLibreEngine({
  viewState,
  layers,
  choropleth = null,
  selectedCode = null,
  hoveredCode = null,
  fitBounds = null,
  resetSignal = 0,
  onFeatureSelect,
  onFeatureHover,
  onViewStateChange,
  onLoad,
  onError,
}: MapEngineProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const choroplethRef = useRef<MapChoroplethSpec | null | undefined>(choropleth);
  const handlersRef = useRef({ onFeatureSelect, onFeatureHover, onViewStateChange, onLoad, onError });
  const initialView = useRef(viewState);

  useLayoutEffect(() => {
    handlersRef.current = { onFeatureSelect, onFeatureHover, onViewStateChange, onLoad, onError };
    choroplethRef.current = choropleth;
  }, [onFeatureSelect, onFeatureHover, onViewStateChange, onLoad, onError, choropleth]);

  const adminLayer = layers.find((l) => l.id === "admin-boundaries" && l.visible);
  const overlayLayers = layers.filter((l) => l.id !== "admin-boundaries");
  const overlayKey = overlayLayers
    .map((layer) => `${layer.id}:${layer.visible}:${layer.sourcePath}:${layer.opacity}:${layer.kind}`)
    .join("|");

  useEffect(() => {
    const el = containerRef.current;
    if (!el || mapRef.current) return;

    const map = new maplibregl.Map({
      container: el,
      style: NEUTRAL_MAP_STYLE,
      center: [initialView.current.center[0], initialView.current.center[1]],
      zoom: initialView.current.zoom,
      bearing: initialView.current.bearing,
      pitch: initialView.current.pitch,
      attributionControl: false,
      maxZoom: 16,
      minZoom: 4,
      renderWorldCopies: false,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
    mapRef.current = map;

    const emitView = () => {
      const c = map.getCenter();
      handlersRef.current.onViewStateChange?.({
        center: [c.lng, c.lat],
        zoom: map.getZoom(),
        bearing: map.getBearing(),
        pitch: map.getPitch(),
      });
    };

    const onErrorEvent = (event: { error?: { message?: string } }) => {
      const message = event.error?.message ?? "The map failed to load a tile or style resource.";
      handlersRef.current.onError?.(message);
    };

    const onWindowResize = () => resizeMap(map);

    map.on("error", onErrorEvent);
    map.on("moveend", emitView);

    map.on("load", () => {
      resizeMap(map);
      requestAnimationFrame(() => {
        resizeMap(map);
        handlersRef.current.onLoad?.();
      });
    });

    const query = (point: maplibregl.PointLike) => {
      if (!map.getLayer(FILL_LAYER)) return null;
      const hits = map.queryRenderedFeatures(point, { layers: [FILL_LAYER] });
      return hits[0] ? featureSelection(hits[0]) : null;
    };

    map.on("mousemove", FILL_LAYER, (event) => {
      map.getCanvas().style.cursor = "pointer";
      handlersRef.current.onFeatureHover?.(query(event.point));
    });
    map.on("mouseleave", FILL_LAYER, () => {
      map.getCanvas().style.cursor = "";
      handlersRef.current.onFeatureHover?.(null);
    });
    map.on("click", FILL_LAYER, (event) => {
      const selection = query(event.point);
      if (selection) handlersRef.current.onFeatureSelect?.(selection);
    });

    window.addEventListener("resize", onWindowResize);
    const resizeObserver =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            resizeMap(map);
          })
        : null;
    resizeObserver?.observe(el);

    return () => {
      window.removeEventListener("resize", onWindowResize);
      resizeObserver?.disconnect();
      map.off("error", onErrorEvent);
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const apply = () => {
      const existing = map.getSource(ADMIN_SOURCE_ID) as maplibregl.VectorTileSource | undefined;
      if (!adminLayer?.sourcePath) {
        if (map.getLayer(SELECTED_LAYER)) map.removeLayer(SELECTED_LAYER);
        if (map.getLayer(HOVER_LAYER)) map.removeLayer(HOVER_LAYER);
        if (map.getLayer(LINE_LAYER)) map.removeLayer(LINE_LAYER);
        if (map.getLayer(FILL_LAYER)) map.removeLayer(FILL_LAYER);
        if (existing) map.removeSource(ADMIN_SOURCE_ID);
        return;
      }
      const url = tileUrl(adminLayer.sourcePath);
      if (!existing) {
        map.addSource(ADMIN_SOURCE_ID, {
          type: "vector",
          tiles: [url],
          minzoom: adminLayer.minZoom ?? 0,
          maxzoom: adminLayer.maxZoom ?? 14,
          promoteId: "code",
        });
        map.addLayer({
          id: FILL_LAYER,
          type: "fill",
          source: ADMIN_SOURCE_ID,
          "source-layer": ADMIN_SOURCE_LAYER,
          paint: {
            "fill-color": DEFAULT_FILL_COLOR,
            "fill-opacity": DEFAULT_FILL_OPACITY,
            "fill-color-transition": { duration: prefersReducedMotion() ? 0 : 280 },
          },
        });
        map.addLayer({
          id: LINE_LAYER,
          type: "line",
          source: ADMIN_SOURCE_ID,
          "source-layer": ADMIN_SOURCE_LAYER,
          paint: {
            "line-color": "#103f2f",
            "line-width": [
              "match",
              ["get", "level"],
              "country",
              2.4,
              "division",
              1.7,
              "district",
              1.1,
              0.65,
            ],
          },
        });
        map.addLayer({
          id: HOVER_LAYER,
          type: "line",
          source: ADMIN_SOURCE_ID,
          "source-layer": ADMIN_SOURCE_LAYER,
          filter: ["==", ["get", "code"], ""],
          paint: { "line-color": "#996f22", "line-width": 3 },
        });
        map.addLayer({
          id: SELECTED_LAYER,
          type: "fill",
          source: ADMIN_SOURCE_ID,
          "source-layer": ADMIN_SOURCE_LAYER,
          filter: ["==", ["get", "code"], ""],
          paint: { "fill-color": "#0b2d21", "fill-opacity": 0.28 },
        });
      } else if (existing.tiles?.[0] !== url) {
        existing.setTiles([url]);
      }
      applyChoroplethPaint(map, choroplethRef.current);
      syncLayerOrder(map);
      resizeMap(map);
    };

    if (map.isStyleLoaded()) apply();
    else map.once("load", apply);
  }, [adminLayer]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (map.isStyleLoaded()) {
      applyChoroplethPaint(map, choropleth);
    } else {
      map.once("load", () => applyChoroplethPaint(map, choropleth));
    }
  }, [choropleth]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const applyOverlays = () => {
      for (const layer of overlayLayers) {
        const sourceId = `${layer.id}-src`;
        const mapLayerId = `${layer.id}-overlay`;
        const enabled = Boolean(layer.visible && layer.sourcePath);

        if (layer.kind === "basemap") {
          if (!enabled) {
            for (const subId of BASEMAP_SUBLAYERS) {
              if (map.getLayer(subId)) map.removeLayer(subId);
            }
            if (map.getSource(sourceId)) map.removeSource(sourceId);
            continue;
          }
          ensurePmtilesProtocol();
          const pmUrl = `pmtiles://${tileUrl(layer.sourcePath)}`;
          if (!map.getSource(sourceId)) {
            map.addSource(sourceId, {
              type: "vector",
              url: pmUrl,
              attribution:
                layer.attribution ?? "© OpenStreetMap contributors (ODbL 1.0) · Internal only",
            });
            map.addLayer({
              id: "basemap-earth",
              type: "fill",
              source: sourceId,
              "source-layer": "earth",
              paint: { "fill-color": "#eee9dd", "fill-opacity": layer.opacity },
            });
            map.addLayer({
              id: "basemap-landuse",
              type: "fill",
              source: sourceId,
              "source-layer": "landuse",
              paint: { "fill-color": "#dfe8de", "fill-opacity": layer.opacity * 0.6 },
            });
            map.addLayer({
              id: "basemap-water",
              type: "fill",
              source: sourceId,
              "source-layer": "water",
              paint: { "fill-color": "#b7cfd9", "fill-opacity": layer.opacity * 0.9 },
            });
            map.addLayer({
              id: "basemap-roads",
              type: "line",
              source: sourceId,
              "source-layer": "roads",
              minzoom: 7,
              paint: {
                "line-color": "#c9c2b2",
                "line-width": ["interpolate", ["linear"], ["zoom"], 7, 0.4, 12, 1.5],
                "line-opacity": layer.opacity * 0.8,
              },
            });
            map.addLayer({
              id: "basemap-boundaries",
              type: "line",
              source: sourceId,
              "source-layer": "boundaries",
              paint: {
                "line-color": "#8f8a7c",
                "line-dasharray": [3, 2],
                "line-width": 0.8,
                "line-opacity": layer.opacity * 0.7,
              },
            });
          } else {
            if (map.getLayer("basemap-earth")) {
              map.setPaintProperty("basemap-earth", "fill-opacity", layer.opacity);
            }
            if (map.getLayer("basemap-landuse")) {
              map.setPaintProperty("basemap-landuse", "fill-opacity", layer.opacity * 0.6);
            }
            if (map.getLayer("basemap-water")) {
              map.setPaintProperty("basemap-water", "fill-opacity", layer.opacity * 0.9);
            }
            if (map.getLayer("basemap-roads")) {
              map.setPaintProperty("basemap-roads", "line-opacity", layer.opacity * 0.8);
            }
            if (map.getLayer("basemap-boundaries")) {
              map.setPaintProperty("basemap-boundaries", "line-opacity", layer.opacity * 0.7);
            }
          }
          continue;
        }

        if (!enabled) {
          if (map.getLayer(mapLayerId)) map.removeLayer(mapLayerId);
          if (map.getSource(sourceId)) map.removeSource(sourceId);
          continue;
        }
        const url = tileUrl(layer.sourcePath);
        const existing = map.getSource(sourceId) as
          | maplibregl.RasterTileSource
          | maplibregl.VectorTileSource
          | undefined;
        if (!existing) {
          if (layer.kind === "raster") {
            map.addSource(sourceId, {
              type: "raster",
              tiles: [url],
              tileSize: 256,
              attribution: layer.attribution ?? undefined,
            });
            map.addLayer({
              id: mapLayerId,
              type: "raster",
              source: sourceId,
              paint: { "raster-opacity": layer.opacity },
            });
          } else {
            map.addSource(sourceId, {
              type: "vector",
              tiles: [url],
              minzoom: layer.minZoom ?? 0,
              maxzoom: layer.maxZoom ?? 14,
              promoteId: "source_feature_id",
              attribution: layer.attribution ?? undefined,
            });
            map.addLayer({
              id: mapLayerId,
              type: "line",
              source: sourceId,
              "source-layer": "rivers",
              paint: {
                "line-color": "#24668a",
                "line-width": ["interpolate", ["linear"], ["zoom"], 5, 0.5, 12, 2.4],
                "line-opacity": layer.opacity,
              },
            });
          }
        } else if ("setTiles" in existing && existing.tiles?.[0] !== url) {
          existing.setTiles([url]);
        }
        if (map.getLayer(mapLayerId)) {
          if (layer.kind === "raster") {
            map.setPaintProperty(mapLayerId, "raster-opacity", layer.opacity);
          } else {
            map.setPaintProperty(mapLayerId, "line-opacity", layer.opacity);
          }
        }
      }
      syncLayerOrder(map);
      resizeMap(map);
    };

    if (map.isStyleLoaded()) applyOverlays();
    else map.once("load", applyOverlays);
  }, [overlayKey, overlayLayers]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map?.getLayer(HOVER_LAYER) || !map.getLayer(SELECTED_LAYER)) return;
    map.setFilter(HOVER_LAYER, ["==", ["get", "code"], hoveredCode ?? ""]);
    map.setFilter(SELECTED_LAYER, ["==", ["get", "code"], selectedCode ?? ""]);
  }, [hoveredCode, selectedCode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !fitBounds) return;
    const duration = prefersReducedMotion() ? 0 : 750;
    map.fitBounds(
      [
        [fitBounds[0], fitBounds[1]],
        [fitBounds[2], fitBounds[3]],
      ],
      { padding: 48, duration, maxZoom: 11 },
    );
  }, [fitBounds]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || resetSignal === 0) return;
    map.jumpTo({
      center: [BANGLADESH_VIEW.center[0], BANGLADESH_VIEW.center[1]],
      zoom: BANGLADESH_VIEW.zoom,
      bearing: 0,
      pitch: 0,
    });
    resizeMap(map);
  }, [resetSignal]);

  return (
    <div className="relative h-full min-h-72 w-full">
      <div
        ref={containerRef}
        data-testid="maplibre-map"
        className="h-full min-h-72 w-full overflow-hidden rounded-xl border border-border-warm"
        role="application"
        aria-label="Interactive map of Bangladesh administrative boundaries"
      />
    </div>
  );
}
