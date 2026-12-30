"use client";

import type { Viewer } from "cesium";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

function loadCesium() {
  window.CESIUM_BASE_URL = "/cesium/";
  return import("cesium");
}

type CesiumModule = Awaited<ReturnType<typeof loadCesium>>;

declare global {
  interface Window {
    CESIUM_BASE_URL?: string;
  }
}

import {
  cameraHeightToZoom,
  cesiumPitchToMaplibreDegrees,
  maplibrePitchToCesiumDegrees,
  terrainObliqueView,
  zoomToCameraHeight,
} from "../camera";
import {
  boundsIntersect,
  containsDegrees,
  ELEVATION_RAMP_MAX_M,
  ELEVATION_RAMP_MIN_M,
  samplePostDegrees,
  TERRAIN_SAMPLE_POSTS,
} from "../terrainPosts";
import {
  BANGLADESH_VIEW,
  type LngLatBounds,
  type MapEngineProps,
  type TerrainDescriptor,
} from "../types";

function apiUrl(path: string): string {
  const relative = path.startsWith("/api/v1")
    ? path
    : `/api/v1${path.startsWith("/") ? path : `/${path}`}`;
  if (typeof window === "undefined") return relative;
  return `${window.location.origin}${relative}`;
}

function applyCamera(Cesium: CesiumModule, viewer: Viewer, viewState: MapEngineProps["viewState"]) {
  const height = viewState.heightMeters ?? zoomToCameraHeight(viewState.zoom, viewState.center[1]);
  viewer.camera.setView({
    destination: Cesium.Cartesian3.fromDegrees(viewState.center[0], viewState.center[1], height),
    orientation: {
      heading: Cesium.Math.toRadians(viewState.bearing),
      pitch: Cesium.Math.toRadians(maplibrePitchToCesiumDegrees(viewState.pitch)),
      roll: 0,
    },
  });
}

function angleDeltaDegrees(a: number, b: number): number {
  const raw = Math.abs(a - b) % 360;
  return raw > 180 ? 360 - raw : raw;
}

/** Camera position Cesium is actually using, for tests. Not a debug hook. */
function formatCamera(Cesium: CesiumModule, viewer: Viewer): string | null {
  const carto = viewer.camera.positionCartographic;
  if (!carto) return null;
  const values = [
    Cesium.Math.toDegrees(carto.longitude),
    Cesium.Math.toDegrees(carto.latitude),
    carto.height,
    Cesium.Math.toDegrees(viewer.camera.heading),
    cesiumPitchToMaplibreDegrees(Cesium.Math.toDegrees(viewer.camera.pitch)),
    Cesium.Math.toDegrees(viewer.camera.roll ?? 0),
  ];
  return values.map((value) => value.toFixed(4)).join(",");
}

/**
 * True when the viewer is already at the URL camera. Zoom↔height is approximate, so height
 * is compared relatively. Used to avoid cancelling a flight we just started and to keep the
 * ellipsoid comparison on the same camera as the real-terrain view.
 */
function cameraMatches(
  Cesium: CesiumModule,
  viewer: Viewer,
  viewState: MapEngineProps["viewState"],
): boolean {
  const carto = viewer.camera.positionCartographic;
  if (!carto) return false;
  const height = viewState.heightMeters ?? zoomToCameraHeight(viewState.zoom, viewState.center[1]);
  if (!(height > 0)) return false;
  const lon = Cesium.Math.toDegrees(carto.longitude);
  const lat = Cesium.Math.toDegrees(carto.latitude);
  const heading = Cesium.Math.toDegrees(viewer.camera.heading);
  const pitch = cesiumPitchToMaplibreDegrees(Cesium.Math.toDegrees(viewer.camera.pitch));
  return (
    Math.abs(lon - viewState.center[0]) < 0.002 &&
    Math.abs(lat - viewState.center[1]) < 0.002 &&
    Math.abs(carto.height - height) / height < 0.05 &&
    angleDeltaDegrees(heading, viewState.bearing) < 1 &&
    Math.abs(pitch - viewState.pitch) < 1
  );
}

function needsTerrainTiles(terrain: TerrainDescriptor | null | undefined): boolean {
  return Boolean(
    terrain?.providerUrl && (terrain.surface === "dem" || terrain.surface === "preview"),
  );
}

function terrainKey(terrain: TerrainDescriptor | null | undefined): string {
  return needsTerrainTiles(terrain) ? `${terrain?.surface}:${terrain?.providerUrl}` : "ellipsoid";
}

const COVERAGE_ENTITY_ID = "bdtwin-terrain-coverage";

/**
 * Tiles encode posts outside the source raster as 0 m (the ellipsoid), and measured heights
 * within ±0.1 m also quantize to 0 m, so only position tells filler from measurement.
 */
function coverageBounds(bounds: unknown): LngLatBounds | null {
  if (!Array.isArray(bounds) || bounds.length !== 4) return null;
  const [w, s, e, n] = bounds as unknown[];
  if (![w, s, e, n].every((v) => typeof v === "number" && Number.isFinite(v))) return null;
  const box = [w, s, e, n] as [number, number, number, number];
  if (box[0] >= box[2] || box[1] >= box[3]) return null;
  if (box[0] <= -180 && box[1] <= -90 && box[2] >= 180 && box[3] >= 90) return null;
  return box;
}

async function verifyTerrainTiles(
  url: string,
): Promise<{ ok: boolean; coverage: LngLatBounds | null }> {
  const failed = { ok: false, coverage: null };
  const layerRes = await fetch(`${apiUrl(url)}/layer.json`);
  if (!layerRes.ok) return failed;
  const layer = (await layerRes.json()) as {
    format?: string;
    bounds?: unknown;
    available?: {
      startX: number;
      startY: number;
      endX: number;
      endY: number;
    }[][];
  };
  const format = layer.format ?? "";
  if (format !== "heightmap-1.0" && !format.startsWith("quantized-mesh")) return failed;
  const available = layer.available ?? [];
  let z = available.length - 1;
  while (z >= 0 && !available[z]?.length) z -= 1;
  const range = z >= 0 ? available[z]?.[0] : undefined;
  if (!range) return failed;
  const tileRes = await fetch(`${apiUrl(url)}/${z}/${range.startX}/${range.startY}.terrain`);
  if (!tileRes.ok) return failed;
  const bytes = await tileRes.arrayBuffer();
  return { ok: bytes.byteLength > 0, coverage: coverageBounds(layer.bounds) };
}

type TerrainOutcome = { kind: "ellipsoid" } | { kind: "tiles"; coverage: LngLatBounds | null };

async function applyTerrain(
  Cesium: CesiumModule,
  viewer: Viewer,
  terrain: TerrainDescriptor | null | undefined,
  onError?: (message: string) => void,
): Promise<TerrainOutcome> {
  viewer.terrainProvider = new Cesium.EllipsoidTerrainProvider();
  const url = terrain?.providerUrl;
  if (!url || (terrain.surface !== "dem" && terrain.surface !== "preview")) {
    return { kind: "ellipsoid" };
  }
  try {
    const verified = await verifyTerrainTiles(url);
    if (!verified.ok) {
      throw new Error("terrain layer.json or a child tile was not received");
    }
    viewer.terrainProvider = await Cesium.CesiumTerrainProvider.fromUrl(apiUrl(url), {
      requestVertexNormals: false,
    });
    return { kind: "tiles", coverage: verified.coverage };
  } catch (err) {
    viewer.terrainProvider = new Cesium.EllipsoidTerrainProvider();
    onError?.(
      `Real terrain tiles failed to load (${err instanceof Error ? err.message : String(err)}). ` +
        "Showing the WGS84 ellipsoid; this is not a DEM surface.",
    );
    return { kind: "ellipsoid" };
  }
}

function elevationRampCanvas(): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 1;
  const context = canvas.getContext("2d");
  if (!context) return canvas;
  const ramp = context.createLinearGradient(0, 0, 128, 0);
  ramp.addColorStop(0, "#1e3a5f");
  ramp.addColorStop(0.12, "#64748b");
  ramp.addColorStop(0.28, "#4d7c0f");
  ramp.addColorStop(0.55, "#a16207");
  ramp.addColorStop(0.8, "#7c2d12");
  ramp.addColorStop(1, "#f8fafc");
  context.fillStyle = ramp;
  context.fillRect(0, 0, 128, 1);
  return canvas;
}

/**
 * Heightmap-1.0 tiles do not carry vertex normals. Cesium 1.146 enables slope
 * lighting only when `terrainProvider.hasVertexNormals` is true, which requires
 * a quantized-mesh normal extension. `requestVertexNormals` does not invent them.
 * Colouring by the mesh height uses the decoded posts directly.
 */
function showElevationRamp(Cesium: CesiumModule, viewer: Viewer) {
  viewer.scene.globe.material = Cesium.Material.fromType("ElevationRamp", {
    minimumHeight: ELEVATION_RAMP_MIN_M,
    maximumHeight: ELEVATION_RAMP_MAX_M,
    image: elevationRampCanvas(),
  });
}

function clearElevationRamp(viewer: Viewer) {
  viewer.scene.globe.material = undefined;
}

async function sampleProvider(
  Cesium: CesiumModule,
  viewer: Viewer,
): Promise<number[] | null> {
  const positions = TERRAIN_SAMPLE_POSTS.map((post) => {
    const degrees = samplePostDegrees(post);
    return Cesium.Cartographic.fromDegrees(degrees.lon, degrees.lat);
  });
  const sampled = await Cesium.sampleTerrainMostDetailed(viewer.terrainProvider, positions);
  return sampled.map((cartographic) => cartographic.height);
}

function flyOblique(
  Cesium: CesiumModule,
  viewer: Viewer,
  fitBounds: LngLatBounds,
  coverage: LngLatBounds,
) {
  const frame = boundsIntersect(fitBounds, coverage) ?? coverage;
  const ridge = samplePostDegrees(TERRAIN_SAMPLE_POSTS[0]);
  const target = containsDegrees(frame, ridge.lon, ridge.lat)
    ? ridge
    : { lon: (frame[0] + frame[2]) / 2, lat: (frame[1] + frame[3]) / 2 };
  const view = terrainObliqueView(target.lon, target.lat);
  const height = view.heightMeters ?? 8_000;
  return viewer.camera.flyTo({
    destination: Cesium.Cartesian3.fromDegrees(view.center[0], view.center[1], height),
    orientation: {
      heading: Cesium.Math.toRadians(view.bearing),
      pitch: Cesium.Math.toRadians(maplibrePitchToCesiumDegrees(view.pitch)),
      roll: 0,
    },
    duration: 1.2,
  });
}

function showCoverage(Cesium: CesiumModule, viewer: Viewer, coverage: LngLatBounds | null) {
  viewer.entities.removeById(COVERAGE_ENTITY_ID);
  if (!coverage) return;
  const [w, s, e, n] = coverage;
  viewer.entities.add({
    id: COVERAGE_ENTITY_ID,
    polyline: {
      positions: Cesium.Cartesian3.fromDegreesArray([w, s, e, s, e, n, w, n, w, s]),
      clampToGround: true,
      width: 1.5,
      material: Cesium.Color.fromCssColorString("#0f766e"),
    },
  });
}

export function CesiumEngine({
  viewState,
  layers,
  selectedCode = null,
  fitBounds = null,
  resetSignal = 0,
  verticalExaggeration = 1,
  terrain = null,
  boundaryVersion = null,
  onFeatureSelect,
  onViewStateChange,
  onLoad,
  onError,
}: MapEngineProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const viewerRef = useRef<Viewer | null>(null);
  const cesiumRef = useRef<CesiumModule | null>(null);
  const handlersRef = useRef({
    onFeatureSelect,
    onViewStateChange,
    onLoad,
    onError,
  });
  const initialView = useRef(viewState);
  const [webglError, setWebglError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [cameraLabel, setCameraLabel] = useState<string | undefined>();
  const [terrainResult, setTerrainResult] = useState<{
    key: string;
    state: "ellipsoid" | "real" | "error";
    coverage: LngLatBounds | null;
    samples: number[] | null;
    view: "oblique" | "url" | "nadir";
  } | null>(null);
  const pitchRef = useRef(viewState.pitch);
  useEffect(() => {
    pitchRef.current = viewState.pitch;
  }, [viewState.pitch]);
  const flownKey = useRef("");

  useLayoutEffect(() => {
    handlersRef.current = {
      onFeatureSelect,
      onViewStateChange,
      onLoad,
      onError,
    };
  }, [onFeatureSelect, onViewStateChange, onLoad, onError]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || viewerRef.current) return;
    let cancelled = false;
    let resize: ResizeObserver | null = null;

    (async () => {
      const Cesium = await loadCesium();
      await import("cesium/Build/Cesium/Widgets/widgets.css");
      if (cancelled) return;
      Cesium.Ion.defaultAccessToken = "";
      let viewer: Viewer;
      try {
        viewer = new Cesium.Viewer(el, {
          animation: false,
          timeline: false,
          geocoder: false,
          homeButton: false,
          sceneModePicker: false,
          baseLayerPicker: false,
          navigationHelpButton: false,
          fullscreenButton: false,
          vrButton: false,
          infoBox: false,
          selectionIndicator: false,
          baseLayer: false,
          terrainProvider: new Cesium.EllipsoidTerrainProvider(),
          skyBox: false,
          requestRenderMode: true,
          maximumRenderTimeChange: Number.POSITIVE_INFINITY,
        });
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        setWebglError(
          `WebGL/Cesium failed to initialise (${message}). 3D mode cannot run in this browser.`,
        );
        handlersRef.current.onError?.(message);
        return;
      }
      if (cancelled) {
        viewer.destroy();
        return;
      }
      viewer.scene.globe.baseColor = Cesium.Color.fromCssColorString("#e8eef4");
      viewer.scene.globe.enableLighting = false;
      viewer.scene.globe.showGroundAtmosphere = false;
      viewer.scene.fog.enabled = false;
      applyCamera(Cesium, viewer, initialView.current);
      viewerRef.current = viewer;
      cesiumRef.current = Cesium;
      if (process.env.NODE_ENV !== "production") {
        // Dev/e2e only: lets Playwright sample the rendered globe. Stripped from production builds.
        (window as unknown as Record<string, unknown>).__bdtwinCesium = {
          Cesium,
          viewer,
        };
      }
      resize = new ResizeObserver(() => {
        if (!viewer.isDestroyed()) {
          viewer.resize();
          viewer.scene.requestRender();
        }
      });
      resize.observe(el);
      viewer.selectedEntityChanged.addEventListener(() => {
        const entity = viewer.selectedEntity;
        const raw = entity?.properties?.code;
        const code =
          (typeof raw === "object" && raw && "getValue" in raw
            ? String((raw as { getValue: () => unknown }).getValue() ?? "")
            : typeof entity?.name === "string"
              ? entity.name
              : "") || "";
        if (code) handlersRef.current.onFeatureSelect?.({ code });
      });
      viewer.camera.moveEnd.addEventListener(() => {
        const carto = viewer.camera.positionCartographic;
        if (!carto) return;
        const lng = Cesium.Math.toDegrees(carto.longitude);
        const lat = Cesium.Math.toDegrees(carto.latitude);
        const label = formatCamera(Cesium, viewer);
        if (label) setCameraLabel(label);
        handlersRef.current.onViewStateChange?.({
          center: [lng, lat],
          zoom: cameraHeightToZoom(carto.height, lat),
          bearing: Cesium.Math.toDegrees(viewer.camera.heading),
          pitch: cesiumPitchToMaplibreDegrees(Cesium.Math.toDegrees(viewer.camera.pitch)),
          heightMeters: carto.height,
        });
      });
      setReady(true);
      handlersRef.current.onLoad?.();
      viewer.scene.requestRender();
    })().catch((err: unknown) => {
      const message = err instanceof Error ? err.message : String(err);
      setWebglError(message);
      handlersRef.current.onError?.(message);
    });

    return () => {
      cancelled = true;
      resize?.disconnect();
      const viewer = viewerRef.current;
      viewerRef.current = null;
      cesiumRef.current = null;
      if (process.env.NODE_ENV !== "production") {
        delete (window as unknown as Record<string, unknown>).__bdtwinCesium;
      }
      if (viewer && !viewer.isDestroyed()) viewer.destroy();
    };
  }, []);

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = cesiumRef.current;
    if (!viewer || !Cesium || viewer.isDestroyed()) return;
    const key = terrainKey(terrain);
    void applyTerrain(Cesium, viewer, terrain, handlersRef.current.onError).then(async (result) => {
      if (viewer.isDestroyed()) return;
      const state =
        result.kind === "tiles" ? "real" : needsTerrainTiles(terrain) ? "error" : "ellipsoid";
      const coverage = result.kind === "tiles" ? result.coverage : null;
      showCoverage(Cesium, viewer, coverage);
      let samples: number[] | null = null;
      if (result.kind === "tiles") {
        showElevationRamp(Cesium, viewer);
        viewer.scene.verticalExaggeration = verticalExaggeration;
        try {
          samples = await sampleProvider(Cesium, viewer);
        } catch {
          samples = null;
        }
      } else {
        clearElevationRamp(viewer);
        viewer.scene.verticalExaggeration = 1;
      }
      if (viewer.isDestroyed()) return;
      setTerrainResult({ key, state, coverage, samples, view: "nadir" });
      viewer.scene.requestRender();
    });
    // Exaggeration is applied by its own effect so a scale change does not reload tiles.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, terrain]);

  const currentKey = terrainKey(terrain);
  const current = terrainResult?.key === currentKey ? terrainResult : null;
  const terrainState: "loading" | "ellipsoid" | "real" | "error" = current
    ? current.state
    : needsTerrainTiles(terrain)
      ? "loading"
      : "ellipsoid";
  const terrainCoverage = current?.state === "real" ? current.coverage : null;
  const terrainSamples = current?.state === "real" ? current.samples : null;
  const terrainView = current?.state === "real" ? current.view : undefined;

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = cesiumRef.current;
    if (!viewer || !Cesium || viewer.isDestroyed()) return;
    if (terrainState !== "real" || !terrainCoverage || !fitBounds || fitBounds.length !== 4) return;
    const key = `${terrainCoverage.join(",")}|${fitBounds.join(",")}`;
    if (pitchRef.current >= 20) {
      setTerrainResult((current) =>
        current && current.state === "real" && current.view !== "url"
          ? { ...current, view: "url" }
          : current,
      );
      return;
    }
    if (flownKey.current === key) {
      setTerrainResult((current) =>
        current && current.state === "real" && current.view !== "oblique"
          ? { ...current, view: "oblique" }
          : current,
      );
      return;
    }
    flownKey.current = key;
    void Promise.resolve(flyOblique(Cesium, viewer, fitBounds, terrainCoverage)).then(() => {
      if (viewer.isDestroyed()) return;
      const label = formatCamera(Cesium, viewer);
      if (label) setCameraLabel(label);
      setTerrainResult((current) =>
        current && current.state === "real" ? { ...current, view: "oblique" } : current,
      );
      viewer.scene.requestRender();
    });
  }, [terrainState, terrainCoverage, fitBounds]);

  useEffect(() => {
    const viewer = viewerRef.current;
    if (!viewer || viewer.isDestroyed()) return;
    viewer.scene.verticalExaggeration = terrainState === "real" ? verticalExaggeration : 1;
    viewer.scene.requestRender();
  }, [verticalExaggeration, terrainState]);

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = cesiumRef.current;
    if (!viewer || !Cesium || viewer.isDestroyed()) return;
    if (resetSignal) applyCamera(Cesium, viewer, BANGLADESH_VIEW);
    // District framing is only for a nadir URL. An explicit pitch is handled below
    // and must not be replaced by a rectangle flight on every camera update.
    if (pitchRef.current >= 20) return;
    if (fitBounds && fitBounds.length === 4 && terrainState !== "real") {
      const rectangle = Cesium.Rectangle.fromDegrees(
        fitBounds[0],
        fitBounds[1],
        fitBounds[2],
        fitBounds[3],
      );
      void viewer.camera.flyTo({ destination: rectangle, duration: 0.6 });
    }
    viewer.scene.requestRender();
  }, [fitBounds, resetSignal, terrainState]);

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = cesiumRef.current;
    if (!viewer || !Cesium || viewer.isDestroyed()) return;
    if (viewState.pitch < 20) return;
    // The ellipsoid comparison reloads the oblique URL. fitBounds is also set for the
    // selected district, and a rectangle flight started while pitch was still 0 would
    // otherwise finish after this and show the district edge instead of the ridge.
    if (!cameraMatches(Cesium, viewer, viewState)) {
      viewer.camera.cancelFlight();
      applyCamera(Cesium, viewer, viewState);
    }
    const label = formatCamera(Cesium, viewer);
    if (label) setCameraLabel(label);
    viewer.scene.requestRender();
  }, [ready, terrainState, viewState]);

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = cesiumRef.current;
    if (!viewer || !Cesium || viewer.isDestroyed()) return;
    let cancelled = false;
    const sources = viewer.dataSources;
    sources.removeAll();
    const qs = boundaryVersion ? `?boundary_version=${encodeURIComponent(boundaryVersion)}` : "";
    void (async () => {
      try {
        const divisions = await Cesium.GeoJsonDataSource.load(
          apiUrl(`/admin-units/geojson${qs ? `${qs}&` : "?"}level=division`),
          {
            stroke: Cesium.Color.fromCssColorString("#4b5563"),
            fill: Cesium.Color.fromCssColorString("#4b5563").withAlpha(0.08),
            strokeWidth: 1,
            clampToGround: true,
          },
        );
        if (!cancelled) {
          await sources.add(divisions);
          divisions.name = "divisions";
        }
        if (selectedCode) {
          const selected = await Cesium.GeoJsonDataSource.load(
            apiUrl(`/admin-units/${encodeURIComponent(selectedCode)}/geometry${qs}`),
            {
              stroke: Cesium.Color.fromCssColorString("#b45309"),
              fill: Cesium.Color.fromCssColorString("#f59e0b").withAlpha(0.06),
              strokeWidth: 3,
              clampToGround: true,
            },
          );
          if (!cancelled) {
            await sources.add(selected);
            selected.name = "selected";
            for (const entity of selected.entities.values) {
              entity.name = selectedCode;
            }
          }
        }
        viewer.scene.requestRender();
      } catch (err) {
        handlersRef.current.onError?.(
          `3D administrative geometry failed (${err instanceof Error ? err.message : String(err)}).`,
        );
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [boundaryVersion, selectedCode, ready]);

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = cesiumRef.current;
    if (!viewer || !Cesium || viewer.isDestroyed()) return;
    const layersToKeep = new Set<string>();
    for (const layer of layers) {
      if (layer.id === "admin-boundaries" || layer.kind !== "raster" || !layer.visible) continue;
      layersToKeep.add(layer.id);
      const existing = [...Array(viewer.imageryLayers.length).keys()]
        .map((i) => viewer.imageryLayers.get(i))
        .find((item) => item && (item as { _bdtwinId?: string })._bdtwinId === layer.id);
      if (existing) {
        existing.alpha = layer.opacity;
        continue;
      }
      const template = apiUrl(layer.sourcePath.replace("{z}/{x}/{y}", "{z}/{x}/{y}"));
      const provider = new Cesium.UrlTemplateImageryProvider({
        url: template,
        tilingScheme: new Cesium.WebMercatorTilingScheme(),
        credit: layer.attribution ?? "",
      });
      const imagery = viewer.imageryLayers.addImageryProvider(provider);
      (imagery as { _bdtwinId?: string })._bdtwinId = layer.id;
      imagery.alpha = layer.opacity;
    }
    for (let i = viewer.imageryLayers.length - 1; i >= 0; i -= 1) {
      const item = viewer.imageryLayers.get(i);
      const id = (item as { _bdtwinId?: string } | undefined)?._bdtwinId;
      if (id && !layersToKeep.has(id)) viewer.imageryLayers.remove(item, true);
    }
    viewer.scene.requestRender();
  }, [layers, ready]);

  if (webglError) {
    return (
      <div
        role="alert"
        className="flex min-h-72 items-center justify-center rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900"
      >
        {webglError}
      </div>
    );
  }

  return (
    <div
      className="relative h-full min-h-72 w-full"
      data-testid="cesium-map"
      data-terrain-state={terrainState}
      data-terrain-coverage={terrainCoverage ? terrainCoverage.join(",") : undefined}
      data-terrain-samples={
        terrainSamples ? terrainSamples.map((height) => height.toFixed(2)).join(",") : undefined
      }
      data-terrain-exaggeration={terrainState === "real" ? String(verticalExaggeration) : undefined}
      data-terrain-view={terrainView}
      data-camera={cameraLabel}
    >
      <div ref={containerRef} className="h-full min-h-72 w-full" />
      {terrainState === "loading" ? (
        <p
          className="absolute left-2 top-2 rounded border border-border-warm bg-surface/95 px-2.5 py-1 text-xs text-ink"
          aria-live="polite"
        >
          Loading licensed terrain tiles…
        </p>
      ) : null}
      <span className="sr-only" data-testid="cesium-terrain-state">
        {terrainState}
      </span>
    </div>
  );
}
