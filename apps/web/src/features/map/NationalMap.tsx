"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { EmptyNotice, ErrorNotice } from "@/components/ui/Panel";
import { browserGet } from "@/lib/api/browser";
import {
  adminUnitSchema,
  envelope,
  pageEnvelope,
  searchHitSchema,
  spatialLayerMetadataSchema,
  spatialLayerSchema,
  terrainStatusSchema,
  type AdminUnit,
  type SearchHit,
  type SpatialLayer,
  type SpatialLayerMetadata,
  type TerrainStatus,
} from "@/lib/api/schemas";

import { AdminPicker } from "./AdminPicker";
import { AdminSearch } from "./AdminSearch";
import { DistrictDrawer } from "./DistrictDrawer";
import { isCountryCode, isCountrySelection } from "./geo-context";
import { LayerPanel } from "./LayerPanel";
import { MapViewport } from "./MapViewport";
import { parseMapSearchParams, serializeMapSearchParams, viewStateFromUrl } from "./map-state";
import { TerrainNotice } from "./TerrainNotice";
import { ViewModeSwitch } from "./ViewModeSwitch";
import {
  BANGLADESH_BOUNDS,
  BANGLADESH_VIEW,
  type LngLatBounds,
  type MapLayerDescriptor,
  type MapSelection,
  type MapViewState,
  type TerrainDescriptor,
  type ViewMode,
} from "./types";

const qs = (params: Record<string, string | number | undefined>): string => {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined) as [string, string][];
  return entries.length ? `?${new URLSearchParams(entries.map(([k, v]) => [k, String(v)]))}` : "";
};

async function fetchAdminUnit(
  code: string,
  boundaryVersion: string | null,
): Promise<{ unit: AdminUnit; childUnits: AdminUnit[] } | { error: string }> {
  const unitRes = await browserGet(
    `/admin-units/${encodeURIComponent(code)}${qs({ boundary_version: boundaryVersion ?? undefined })}`,
    envelope(adminUnitSchema),
  );
  if (!unitRes.ok) return { error: unitRes.message };
  const unit = unitRes.data.data;
  if (unit.children_count <= 0) return { unit, childUnits: [] };
  const childRes = await browserGet(
    `/admin-units/${encodeURIComponent(unit.code)}/children${qs({
      limit: 500,
      boundary_version: boundaryVersion ?? undefined,
    })}`,
    pageEnvelope(adminUnitSchema),
  );
  return { unit, childUnits: childRes.ok ? childRes.data.data : [] };
}

function toTerrainDescriptor(status: TerrainStatus): TerrainDescriptor {
  return {
    surface: status.surface,
    providerUrl: status.provider_url,
    attribution: status.attribution,
    verticalDatum: status.vertical_datum,
    resolution: status.resolution,
    coverage: status.coverage,
    limitations: status.limitations,
    isPreview: status.is_preview,
    version: status.version,
  };
}

export function NationalMap({ variant = "workspace" }: { variant?: "workspace" | "overview" }) {
  const router = useRouter();
  const pathname = usePathname() ?? "/map";
  const searchParams = useSearchParams();
  const urlState = useMemo(() => parseMapSearchParams(searchParams ?? new URLSearchParams()), [searchParams]);

  const [layers, setLayers] = useState<SpatialLayer[] | null>(null);
  const [metadata, setMetadata] = useState<SpatialLayerMetadata | null>(null);
  const [districts, setDistricts] = useState<AdminUnit[]>([]);
  const [selected, setSelected] = useState<AdminUnit | null>(null);
  const [childUnits, setChildUnits] = useState<AdminUnit[]>([]);
  const [searchResult, setSearchResult] = useState<{ q: string; hits: SearchHit[] }>({ q: "", hits: [] });
  const [query, setQuery] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [tileError, setTileError] = useState<string | null>(null);
  const [mapLoading, setMapLoading] = useState(true);
  const [fitBounds, setFitBounds] = useState<LngLatBounds | null>(null);
  const [verticalExaggeration, setVerticalExaggeration] = useState<1 | 2>(1);
  const [resetSignal, setResetSignal] = useState(0);
  const [hovered, setHovered] = useState<MapSelection | null>(null);
  const [opacity, setOpacity] = useState<Record<string, number>>({});
  const [terrain, setTerrain] = useState<TerrainDescriptor | null>(null);
  const [urlSelection, setUrlSelection] = useState(urlState.selectedCode);
  const viewRef = useRef<MapViewState>(viewStateFromUrl(urlState));
  const replaceTimer = useRef<number | null>(null);
  const selectedCodeRef = useRef<string | null>(null);
  const viewModeRef = useRef<ViewMode>(urlState.viewMode);
  const pitchRef = useRef(urlState.pitch);
  useEffect(() => {
    pitchRef.current = urlState.pitch;
  }, [urlState.pitch]);

  if (urlState.selectedCode !== urlSelection) {
    setUrlSelection(urlState.selectedCode);
    if (!urlState.selectedCode) {
      setSelected(null);
      setChildUnits([]);
    }
  }

  const trimmedQuery = query.trim();
  const hits = trimmedQuery.length < 2 ? [] : searchResult.q === trimmedQuery ? searchResult.hits : [];
  const searching = trimmedQuery.length >= 2 && searchResult.q !== trimmedQuery;

  const admin = layers?.find((l) => l.slug === "admin-boundaries");
  const available = Boolean(admin?.available && admin.publication?.tile_template);
  const boundaryVersion = urlState.boundaryVersion ?? admin?.publication?.boundary_version ?? null;

  const writeUrl = useCallback(
    (next: Partial<typeof urlState> & { center?: MapViewState["center"]; zoom?: number }) => {
      const merged = {
        selectedCode: next.selectedCode !== undefined ? next.selectedCode : urlState.selectedCode,
        center: next.center ?? urlState.center,
        zoom: next.zoom ?? urlState.zoom,
        bearing: next.bearing ?? urlState.bearing,
        pitch: next.pitch ?? urlState.pitch,
        viewMode: next.viewMode ?? urlState.viewMode,
        boundaryVersion: next.boundaryVersion !== undefined ? next.boundaryVersion : urlState.boundaryVersion,
        visibleLayers: next.visibleLayers ?? urlState.visibleLayers,
      };
      const params = serializeMapSearchParams(merged);
      const href = params.toString() ? `${pathname}?${params}` : pathname;
      router.replace(href, { scroll: false });
    },
    [pathname, router, urlState],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const layerRes = await browserGet("/spatial/layers", envelope(spatialLayerSchema.array()));
      if (cancelled) return;
      if (!layerRes.ok) {
        setLoadError(layerRes.message);
        setLayers([]);
        return;
      }
      setLayers(layerRes.data.data);
      const served = layerRes.data.data.find((l) => l.slug === "admin-boundaries" && l.available);
      if (!served) {
        setMapLoading(false);
        return;
      }
      const [metaRes, districtRes] = await Promise.all([
        browserGet("/spatial/layers/admin-boundaries/metadata", envelope(spatialLayerMetadataSchema)),
        browserGet(
          `/admin-units${qs({ level: "district", limit: 500, boundary_version: urlState.boundaryVersion ?? undefined })}`,
          pageEnvelope(adminUnitSchema),
        ),
      ]);
      if (cancelled) return;
      if (metaRes.ok) setMetadata(metaRes.data.data);
      if (districtRes.ok) setDistricts(districtRes.data.data);
      else setLoadError(districtRes.message);
      const terrainRes = await browserGet("/spatial/terrain/status", envelope(terrainStatusSchema));
      if (!cancelled && terrainRes.ok) setTerrain(toTerrainDescriptor(terrainRes.data.data));
    })();
    return () => {
      cancelled = true;
    };
  }, [urlState.boundaryVersion]);

  const selectNational = useCallback(
    (opts?: { fit?: boolean }) => {
      if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
      selectedCodeRef.current = null;
      setSelected(null);
      setChildUnits([]);
      setLoadError(null);
      setTileError(null);
      if (opts?.fit !== false) {
        setFitBounds(BANGLADESH_BOUNDS);
      } else {
        setFitBounds(null);
      }
      writeUrl({
        selectedCode: null,
        center: BANGLADESH_VIEW.center,
        zoom: BANGLADESH_VIEW.zoom,
      });
    },
    [writeUrl],
  );

  const selectCode = useCallback(
    async (code: string | null, opts?: { fit?: boolean }) => {
      if (!code || isCountryCode(code)) {
        selectNational({ fit: opts?.fit });
        return;
      }
      const result = await fetchAdminUnit(code, boundaryVersion);
      if ("error" in result) {
        setLoadError(result.error);
        return;
      }
      selectedCodeRef.current = result.unit.code;
      setSelected(result.unit);
      setChildUnits(result.childUnits);
      setLoadError(null);
      if (opts?.fit !== false && result.unit.bbox && result.unit.bbox.length >= 4) {
        setFitBounds([result.unit.bbox[0]!, result.unit.bbox[1]!, result.unit.bbox[2]!, result.unit.bbox[3]!]);
      }
      writeUrl({
        selectedCode: result.unit.code,
        center:
          result.unit.centroid && result.unit.centroid.length >= 2
            ? [result.unit.centroid[0]!, result.unit.centroid[1]!]
            : urlState.center,
        zoom: result.unit.level === "upazila" ? 10 : result.unit.level === "district" ? 8 : 6.5,
      });
    },
    [boundaryVersion, selectNational, urlState.center, writeUrl],
  );

  const onFeatureSelect = useCallback(
    (sel: MapSelection) => {
      if (isCountrySelection(sel)) {
        selectNational({ fit: true });
        return;
      }
      void selectCode(sel.code);
    },
    [selectCode, selectNational],
  );

  useEffect(() => {
    const code = urlState.selectedCode;
    if (!code || isCountryCode(code)) {
      selectedCodeRef.current = null;
      return;
    }
    if (selectedCodeRef.current === code) return;
    let cancelled = false;
    void fetchAdminUnit(code, boundaryVersion).then((result) => {
      if (cancelled) return;
      if ("error" in result) {
        setLoadError(result.error);
        return;
      }
      selectedCodeRef.current = result.unit.code;
      setSelected(result.unit);
      setChildUnits(result.childUnits);
      setLoadError(null);
      // A pitched URL is already a 3D camera. Fitting the district rectangle would
      // replace it, including on the ellipsoid comparison reload. Read the ref so a
      // later camera write does not cancel this fetch.
      if (pitchRef.current < 20 && result.unit.bbox && result.unit.bbox.length >= 4) {
        setFitBounds([result.unit.bbox[0]!, result.unit.bbox[1]!, result.unit.bbox[2]!, result.unit.bbox[3]!]);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [urlState.selectedCode, boundaryVersion]);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) return;
    const controller = new AbortController();
    const handle = window.setTimeout(() => {
      void browserGet(
        `/spatial/admin/search${qs({ q, limit: 20, boundary_version: boundaryVersion ?? undefined })}`,
        pageEnvelope(searchHitSchema),
        { signal: controller.signal },
      ).then((res) => {
        if (controller.signal.aborted) return;
        setSearchResult({ q, hits: res.ok ? res.data.data : [] });
      });
    }, 180);
    return () => {
      controller.abort();
      window.clearTimeout(handle);
    };
  }, [query, boundaryVersion]);

  const mapLayers: MapLayerDescriptor[] = useMemo(() => {
    if (!layers) return [];
    return layers
      .filter((layer) => ["admin-boundaries", "basemap", "rivers", "land-cover"].includes(layer.slug))
      .flatMap((layer) => {
        const template = layer.publication?.tile_template;
        if (!template) return [];
        const kind =
          layer.slug === "admin-boundaries"
            ? "admin-boundaries"
            : layer.kind === "basemap"
              ? "basemap"
              : layer.kind === "raster"
                ? "raster"
                : "vector";
        const temporal =
          layer.temporal_type === "reference_year" && layer.reference_date
            ? `Reference ${layer.reference_date.slice(0, 4)}`
            : "Static";
        return [
          {
            id: layer.slug,
            title: layer.name,
            kind,
            sourcePath: template,
            datasetSlug: layer.dataset_slug ?? layer.slug,
            dataNature: "reference",
            isDemo: layer.is_demo,
            visible: urlState.visibleLayers.includes(layer.slug),
            opacity: opacity[layer.slug] ?? layer.opacity_default,
            attribution: layer.attribution,
            minZoom: layer.min_zoom,
            maxZoom: layer.max_zoom,
            legend: (layer.legend as MapLayerDescriptor["legend"]) ?? null,
            description: layer.description,
            version: layer.publication?.version ?? null,
            temporalLabel: temporal,
            limitations: layer.limitations,
            availability: layer.availability,
          } satisfies MapLayerDescriptor,
        ];
      });
  }, [layers, opacity, urlState.visibleLayers]);

  const onViewStateChange = useCallback(
    (next: MapViewState) => {
      viewRef.current = next;
      if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
      replaceTimer.current = window.setTimeout(() => {
        writeUrl({
          selectedCode: selectedCodeRef.current ?? urlState.selectedCode,
          viewMode: viewModeRef.current,
          center: next.center,
          zoom: next.zoom,
          bearing: next.bearing,
          pitch: next.pitch,
        });
      }, 400);
    },
    [urlState.selectedCode, writeUrl],
  );

  useEffect(() => {
    return () => {
      if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
    };
  }, []);

  const setViewMode = useCallback(
    (viewMode: ViewMode) => {
      if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
      viewModeRef.current = viewMode;
      const camera = viewRef.current;
      writeUrl({
        viewMode,
        selectedCode: selectedCodeRef.current ?? urlState.selectedCode,
        center: camera.center,
        zoom: camera.zoom,
        bearing: camera.bearing,
        pitch: camera.pitch,
      });
    },
    [urlState.selectedCode, writeUrl],
  );

  const resetMap = useCallback(() => {
    if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
    setFitBounds(null);
    setTileError(null);
    setLoadError(null);
    setResetSignal((n) => n + 1);
    viewRef.current = BANGLADESH_VIEW;
    viewModeRef.current = "2d";
    selectedCodeRef.current = null;
    setSelected(null);
    setChildUnits([]);
    writeUrl({
      selectedCode: null,
      viewMode: "2d",
      center: BANGLADESH_VIEW.center,
      zoom: BANGLADESH_VIEW.zoom,
      bearing: 0,
      pitch: 0,
    });
  }, [writeUrl]);

  const compact = variant === "overview";

  return (
    <div data-testid="national-map" className={compact ? "grid gap-4" : "grid gap-4 xl:grid-cols-4"}>
      <div className={compact ? "" : "xl:col-span-3"}>
        <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
          <div className={compact ? "w-full" : "min-w-64 flex-1"}>
            <AdminSearch
              query={query}
              onQueryChange={setQuery}
              hits={hits}
              loading={searching}
              onSelect={(code) => void selectCode(code)}
            />
          </div>
          <ViewModeSwitch mode={urlState.viewMode} onChange={setViewMode} />
          <button
            type="button"
            data-testid="reset-map"
            onClick={resetMap}
            className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
          >
            Reset map
          </button>
        </div>

        {loadError && <ErrorNotice failure={{ ok: false, kind: "http", status: null, code: "map_error", message: loadError, requestId: null }} what="the national map" />}
        {tileError && (
          <div
            role="alert"
            data-testid="map-fallback-alert"
            className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900"
          >
            <div>
              <p className="font-medium">
                {urlState.viewMode === "3d" ? "3D view / tile fallback:" : "Map tile error:"}{" "}
                {tileError}
              </p>
              <p className="mt-0.5 text-xs text-red-800">
                The 64-district list, search box, and district drawer remain available while tiles
                recover.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {urlState.viewMode === "3d" && (
                <button
                  type="button"
                  data-testid="fallback-to-2d"
                  onClick={() => {
                    setTileError(null);
                    setViewMode("2d");
                  }}
                  className="rounded-md bg-brand-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-700"
                >
                  Return to 2D map
                </button>
              )}
              <button
                type="button"
                onClick={() => setTileError(null)}
                className="rounded-md border border-red-300 bg-white px-2.5 py-1.5 text-xs font-medium text-red-900 hover:bg-red-100"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}
        {!available && layers !== null && (
          <EmptyNotice>
            Administrative boundaries are not published for this deployment. Internal display
            requires an approved_internal publication; public deployments do not receive protected
            geometry.
          </EmptyNotice>
        )}

        <div className={compact ? "h-80" : "h-[60vh] min-h-80"} aria-busy={mapLoading}>
          {mapLoading && available && (
            <p className="sr-only" aria-live="polite">
              Loading map
            </p>
          )}
          <MapViewport
            engine={urlState.viewMode === "3d" ? "cesium" : "maplibre"}
            viewState={viewStateFromUrl(urlState)}
            layers={mapLayers}
            selectedCode={selected?.code ?? urlState.selectedCode}
            hoveredCode={hovered?.code ?? null}
            fitBounds={fitBounds}
            resetSignal={resetSignal}
            verticalExaggeration={verticalExaggeration}
            terrain={terrain}
            boundaryVersion={boundaryVersion}
            onFeatureSelect={onFeatureSelect}
            onFeatureHover={setHovered}
            onViewStateChange={onViewStateChange}
            onLoad={() => setMapLoading(false)}
            onError={setTileError}
          />
        </div>
        {urlState.viewMode === "3d" ? (
          <TerrainNotice
            terrain={terrain}
            exaggeration={verticalExaggeration}
            onExaggeration={setVerticalExaggeration}
          />
        ) : null}
        <p className="mt-2 text-xs text-slate-600" data-testid="map-attribution">
          {metadata?.attribution ?? admin?.attribution ?? "No basemap is configured. Administrative boundaries are shown on a neutral background."}
          {metadata && !metadata.government_certified
            ? " Boundaries are not government-certified."
            : ""}
          {mapLayers
            .filter(
              (layer) => layer.visible && layer.attribution && layer.id !== "admin-boundaries",
            )
            .map((layer) => ` ${layer.title}: ${layer.attribution}`)
            .join("")}
          {urlState.viewMode === "3d" &&
          (terrain?.surface === "dem" || terrain?.surface === "preview") &&
          terrain.attribution
            ? ` Terrain: ${terrain.attribution}`
            : ""}
          {hovered?.name ? ` Hover: ${hovered.name}.` : ""}
        </p>
      </div>

      {!compact && (
        <div className="space-y-4">
          {layers && (
            <LayerPanel
              layers={layers}
              visibleIds={urlState.visibleLayers}
              opacity={opacity}
              onToggle={(slug, visible) => {
                const next = visible
                  ? [...new Set([...urlState.visibleLayers, slug])]
                  : urlState.visibleLayers.filter((id) => id !== slug);
                writeUrl({ visibleLayers: next });
              }}
              onOpacity={(slug, value) => setOpacity((current) => ({ ...current, [slug]: value }))}
            />
          )}
          <section aria-labelledby="district-list-heading">
            <h2 id="district-list-heading" className="mb-2 text-sm font-semibold text-slate-900">
              Districts ({districts.length})
            </h2>
            <p className="mb-2 text-xs text-slate-600">
              Selecting from this list is equivalent to selecting on the map.
            </p>
            <AdminPicker
              units={districts}
              selectedCode={selected?.code ?? urlState.selectedCode}
              onSelect={(code) => void selectCode(code)}
              labelledBy="district-list-heading"
            />
          </section>
          <DistrictDrawer
            unit={selected}
            childUnits={childUnits}
            metadata={metadata}
            onClose={() => void selectCode(null)}
            onSelectChild={(code) => void selectCode(code)}
          />
          {!selected && (
            <p className="text-sm text-slate-600">Select a district from the list, search, or the map.</p>
          )}
        </div>
      )}
    </div>
  );
}
