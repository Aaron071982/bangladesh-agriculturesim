"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { DataNatureBadge } from "@/components/ui/Badges";
import { EmptyNotice, ErrorNotice } from "@/components/ui/Panel";
import { browserGet } from "@/lib/api/browser";
import {
  adminUnitSchema,
  alertsSummarySchema,
  envelope,
  pageEnvelope,
  searchHitSchema,
  spatialLayerMetadataSchema,
  spatialLayerSchema,
  terrainStatusSchema,
  timelineSeriesSchema,
  type AdminUnit,
  type AlertsSummary,
  type SearchHit,
  type SpatialLayer,
  type SpatialLayerMetadata,
  type TerrainStatus,
  type TimelineSeries,
} from "@/lib/api/schemas";

import { AdminPicker } from "./AdminPicker";
import { AdminSearch } from "./AdminSearch";
import {
  buildChoroplethSpec,
  CHOROPLETH_OPTIONS,
  PILOT_PRESETS,
  type ChoroplethMetricId,
} from "./choropleth";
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

  // Interactive GIS overlays: 7-mode choropleth, 12-year timeline animation, district compare
  const [timeline, setTimeline] = useState<TimelineSeries | null>(null);
  const [alerts, setAlerts] = useState<AlertsSummary | null>(null);
  const [metricId, setMetricId] = useState<ChoroplethMetricId>("boundaries");
  const [yearIndex, setYearIndex] = useState<number>(0);
  const [playing, setPlaying] = useState(false);
  const [pinnedUnits, setPinnedUnits] = useState<AdminUnit[]>([]);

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

  // Fetch cached 12-year Boro timeline + DSS-06 alerts for interactive choropleths (non-blocking)
  useEffect(() => {
    if (variant !== "workspace") return;
    let cancelled = false;
    void Promise.all([
      browserGet("/analytics/timeline?crop_code=rice_boro", envelope(timelineSeriesSchema)),
      browserGet("/analytics/alerts", envelope(alertsSummarySchema)),
    ]).then(([tlRes, alRes]) => {
      if (cancelled) return;
      if (tlRes.ok && tlRes.data.data.years.length > 0) {
        setTimeline(tlRes.data.data);
        setYearIndex(tlRes.data.data.years.length - 1);
      }
      if (alRes.ok) {
        setAlerts(alRes.data.data);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [variant]);

  const activeMetricOption = useMemo(
    () => CHOROPLETH_OPTIONS.find((o) => o.id === metricId) ?? CHOROPLETH_OPTIONS[0]!,
    [metricId],
  );

  // Smooth timeline playback across 12 crop-years
  useEffect(() => {
    if (!playing || !timeline || timeline.years.length < 2 || !activeMetricOption.supportsTimeline) {
      return;
    }
    const id = window.setInterval(() => {
      setYearIndex((prev) => (prev + 1) % timeline.years.length);
    }, 1050);
    return () => window.clearInterval(id);
  }, [playing, timeline, activeMetricOption.supportsTimeline]);

  const choropleth = useMemo(
    () =>
      urlState.viewMode === "2d" && variant === "workspace"
        ? buildChoroplethSpec(metricId, timeline, yearIndex, alerts)
        : null,
    [urlState.viewMode, variant, metricId, timeline, yearIndex, alerts],
  );

  const activeYearData = useMemo(() => {
    if (!timeline || timeline.years.length === 0) return null;
    const idx = Math.max(0, Math.min(yearIndex, timeline.years.length - 1));
    return timeline.years[idx] ?? null;
  }, [timeline, yearIndex]);

  const districtMetricLookup = useMemo(() => {
    const map = new Map<
      string,
      {
        yield_t_ha: number | null;
        production_kt: number | null;
        area_kha: number | null;
        irrigation_mcm: number | null;
        min_spei3: number | null;
        alertCount: number;
      }
    >();
    const alertCounts: Record<string, number> = {};
    if (alerts) {
      for (const a of alerts.alerts) {
        if (a.admin_code) alertCounts[a.admin_code] = (alertCounts[a.admin_code] ?? 0) + 1;
      }
    }
    if (activeYearData) {
      for (const pt of activeYearData.top_districts) {
        map.set(pt.admin_code, {
          yield_t_ha: pt.yield_t_ha,
          production_kt: pt.production_mt !== null ? pt.production_mt / 1000 : null,
          area_kha: pt.area_ha !== null ? pt.area_ha / 1000 : null,
          irrigation_mcm: pt.irrigation_volume_mcm,
          min_spei3: pt.min_spei3,
          alertCount: alertCounts[pt.admin_code] ?? 0,
        });
      }
    }
    return map;
  }, [activeYearData, alerts]);

  const toggleCompare = useCallback((unit: AdminUnit) => {
    setPinnedUnits((prev) => {
      if (prev.some((u) => u.code === unit.code)) {
        return prev.filter((u) => u.code !== unit.code);
      }
      if (prev.length >= 2) {
        return [prev[1]!, unit];
      }
      return [...prev, unit];
    });
  }, []);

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
    async (code: string | null, opts?: { fit?: boolean; viewMode?: ViewMode }) => {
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
      if (opts?.viewMode) {
        viewModeRef.current = opts.viewMode;
      }
      writeUrl({
        selectedCode: result.unit.code,
        viewMode: opts?.viewMode ?? urlState.viewMode,
        center:
          result.unit.centroid && result.unit.centroid.length >= 2
            ? [result.unit.centroid[0]!, result.unit.centroid[1]!]
            : urlState.center,
        zoom: result.unit.level === "upazila" ? 10 : result.unit.level === "district" ? 8 : 6.5,
      });
    },
    [boundaryVersion, selectNational, urlState.center, urlState.viewMode, writeUrl],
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
    setPlaying(false);
    setMetricId("boundaries");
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
  const hasThematicData = Boolean(timeline && timeline.years.length > 0);

  return (
    <div data-testid="national-map" className={compact ? "grid gap-4" : "grid gap-5 xl:grid-cols-4"}>
      <div className={compact ? "" : "space-y-3 xl:col-span-3"}>
        <div className="flex flex-wrap items-end justify-between gap-3">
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
            className="rounded-lg border border-border-warm bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition-colors hover:bg-surface-inset"
          >
            Reset map
          </button>
        </div>

        {/* Interactive GIS Choropleth + Timeline + Pilot Fly-To Toolbar (workspace mode) */}
        {!compact && (
          <div
            data-testid="map-gis-toolbar"
            className="bd-card space-y-3 rounded-xl p-3.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Thematic map overlay">
                {CHOROPLETH_OPTIONS.map((opt) => {
                  const disabled =
                    opt.id !== "boundaries" &&
                    ((opt.id === "alerts" && !alerts) || (opt.id !== "alerts" && !hasThematicData));
                  const active = metricId === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      disabled={disabled}
                      data-testid={`choropleth-btn-${opt.id}`}
                      aria-pressed={active}
                      onClick={() => {
                        setMetricId(opt.id);
                        if (!opt.supportsTimeline) setPlaying(false);
                        if (urlState.viewMode === "3d" && opt.id !== "boundaries") {
                          setViewMode("2d");
                        }
                      }}
                      className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold transition-all duration-150 ${
                        active
                          ? "bg-brand-800 text-surface-raised"
                          : disabled
                            ? "cursor-not-allowed bg-surface-inset/50 text-ink-subtle/60"
                            : "border border-border-warm bg-canvas text-ink hover:border-brand-600/50 hover:bg-brand-50"
                      }`}
                    >
                      {opt.shortLabel}
                    </button>
                  );
                })}
              </div>
              <DataNatureBadge nature={activeMetricOption.dataNature} />
            </div>

            {/* 12-Year Crop-Year Timeline Scrubber when a temporal choropleth is active */}
            {activeMetricOption.supportsTimeline && timeline && timeline.years.length > 0 && activeYearData && (
              <div
                data-testid="map-timeline-scrubber"
                className="flex flex-wrap items-center gap-3 rounded-lg border border-border-subtle bg-canvas px-3 py-2"
              >
                <button
                  type="button"
                  data-testid="map-timeline-play"
                  onClick={() => setPlaying((p) => !p)}
                  className="rounded-md bg-brand-800 px-3 py-1 text-xs font-semibold text-surface-raised transition-colors hover:bg-brand-700"
                >
                  {playing ? "Pause" : "Play 12 yr"}
                </button>
                <div className="flex min-w-44 flex-1 items-center gap-2.5">
                  <span className="font-mono text-xs font-semibold text-brand-900">
                    {activeYearData.period_label}
                  </span>
                  <input
                    type="range"
                    aria-label="Crop year timeline"
                    min={0}
                    max={timeline.years.length - 1}
                    value={yearIndex}
                    onChange={(e) => {
                      setPlaying(false);
                      setYearIndex(Number(e.target.value));
                    }}
                    className="h-1.5 flex-1 accent-brand-800"
                  />
                </div>
                <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-ink-muted">
                  <span>
                    National:{" "}
                    <strong className="text-ink">
                      {(activeYearData.national_production_mt / 1_000_000).toFixed(2)} Mt
                    </strong>
                  </span>
                  <span>
                    Yield:{" "}
                    <strong className="text-ink">
                      {activeYearData.national_weighted_yield_t_ha?.toFixed(2) ?? "NULL"} t/ha
                    </strong>
                  </span>
                  <span>{activeYearData.districts_reporting}/64 districts</span>
                </div>
              </div>
            )}

            {/* Quick Fly-To Pilot Presets */}
            <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-xs">
              <span className="mr-1 font-medium text-ink-muted">Quick fly-to:</span>
              {PILOT_PRESETS.map((preset) => {
                const isSelected =
                  (preset.code === null && !selected) || (preset.code !== null && selected?.code === preset.code);
                return (
                  <button
                    key={preset.id}
                    type="button"
                    data-testid={`flyto-${preset.id}`}
                    onClick={() => {
                      if (preset.code === null) {
                        selectNational({ fit: true });
                      } else {
                        void selectCode(preset.code, {
                          fit: true,
                          viewMode: preset.prefer3d ? "3d" : undefined,
                        });
                      }
                    }}
                    className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      isSelected
                        ? "border-brand-700 bg-brand-50 text-brand-900"
                        : "border-border-warm bg-surface text-ink hover:bg-surface-inset"
                    }`}
                    title={preset.region}
                  >
                    {preset.label}
                    <span className="ml-1 text-ink-subtle">· {preset.region}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {loadError && (
          <ErrorNotice
            failure={{ ok: false, kind: "http", status: null, code: "map_error", message: loadError, requestId: null }}
            what="the national map"
          />
        )}
        {tileError && (
          <div
            role="alert"
            data-testid="map-fallback-alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-300 bg-red-50/90 p-3 text-sm text-red-900"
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
                  className="rounded-md bg-brand-800 px-3 py-1.5 text-xs font-medium text-surface-raised hover:bg-brand-700"
                >
                  Return to 2D map
                </button>
              )}
              <button
                type="button"
                onClick={() => setTileError(null)}
                className="rounded-md border border-red-300 bg-surface px-2.5 py-1.5 text-xs font-medium text-red-900 hover:bg-red-100"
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

        <div className={`relative ${compact ? "h-80" : "h-[62vh] min-h-96"}`} aria-busy={mapLoading}>
          {mapLoading && available && (
            <p className="sr-only" aria-live="polite">
              Loading map
            </p>
          )}
          <MapViewport
            engine={urlState.viewMode === "3d" ? "cesium" : "maplibre"}
            viewState={viewStateFromUrl(urlState)}
            layers={mapLayers}
            choropleth={choropleth}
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

          {/* Dynamic Choropleth Color Scale Legend HUD */}
          {!compact && choropleth && (
            <div
              data-testid="map-choropleth-legend"
              className="pointer-events-auto absolute left-3 top-3 z-10 max-w-60 rounded-lg border border-border-warm bg-surface/95 p-2.5 text-xs text-ink"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-ink">{choropleth.metricLabel}</span>
                <span className="font-mono text-[10px] text-ink-muted">{choropleth.periodLabel}</span>
              </div>
              <ul className="mt-1.5 space-y-1">
                {choropleth.stops.map((stop) => (
                  <li key={stop.label} className="flex items-center gap-2 text-[11px] text-ink-muted">
                    <span
                      className="inline-block h-2.5 w-4 shrink-0 rounded-[2px] border border-ink/15"
                      style={{ backgroundColor: stop.color }}
                    />
                    <span className="font-mono">{stop.label}</span>
                  </li>
                ))}
                {choropleth.metricId !== "alerts" && (
                  <li className="flex items-center gap-2 text-[11px] text-ink-subtle">
                    <span
                      className="inline-block h-2.5 w-4 shrink-0 rounded-[2px] border border-ink/15"
                      style={{ backgroundColor: "#dcd6c7" }}
                    />
                    <span className="font-mono">NULL / No data</span>
                  </li>
                )}
              </ul>
            </div>
          )}

          {/* Live Floating Hover Inspector HUD */}
          {!compact && hovered?.name && (
            <div
              data-testid="map-hover-hud"
              className="pointer-events-none absolute bottom-3 left-3 z-10 rounded-lg border border-border-warm bg-surface/95 px-3 py-2 text-xs text-ink"
            >
              <p className="font-display text-sm font-semibold text-ink">{hovered.name}</p>
              <p className="font-mono text-[11px] text-ink-muted">
                {hovered.code}
                {choropleth && (
                  <>
                    {" · "}
                    <strong className="text-brand-800">
                      {choropleth.formattedByCode[hovered.code] ??
                        (choropleth.metricId === "alerts" ? "0 alerts" : "NULL")}
                    </strong>
                  </>
                )}
              </p>
            </div>
          )}
        </div>

        {/* Side-by-Side District Comparison Card */}
        {!compact && pinnedUnits.length > 0 && (
          <section
            data-testid="district-compare-panel"
            aria-label="District comparison"
            className="bd-card rounded-xl p-4"
          >
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-display text-base font-semibold text-ink">
                  Side-by-side district comparison
                  {activeYearData ? ` (${activeYearData.period_label})` : ""}
                </h2>
                <p className="text-xs text-ink-muted">
                  {pinnedUnits.length === 1
                    ? "Select a second district and click “+ Pin to compare” to compute side-by-side deltas."
                    : "Comparing official Boro statistics, FAO-56 irrigation, SPEI-3 drought stress, and DSS-06 alerts."}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPinnedUnits([])}
                className="rounded-md border border-border-warm bg-surface-inset px-2.5 py-1 text-xs font-semibold text-ink hover:bg-canvas"
              >
                Clear comparison
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border-warm text-ink-muted">
                    <th className="py-2 pr-3 font-semibold">Metric</th>
                    {pinnedUnits.map((u) => (
                      <th key={u.code} className="py-2 pr-3 font-semibold text-ink">
                        {u.name_en} <span className="font-mono font-normal text-ink-muted">({u.code})</span>
                      </th>
                    ))}
                    {pinnedUnits.length === 2 && <th className="py-2 font-semibold text-brand-800">Delta (B − A)</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle font-mono">
                  {(
                    [
                      ["Boro yield (t/ha)", "yield_t_ha", (v: number) => v.toFixed(2)],
                      ["Boro production (kt)", "production_kt", (v: number) => Math.round(v).toLocaleString()],
                      ["Harvested area (kha)", "area_kha", (v: number) => v.toFixed(1)],
                      ["Est. irrigation (Mm³)", "irrigation_mcm", (v: number) => Math.round(v).toLocaleString()],
                      ["Min SPEI-3 drought", "min_spei3", (v: number) => v.toFixed(2)],
                      ["Active DSS-06 alerts", "alertCount", (v: number) => String(v)],
                    ] as const
                  ).map(([label, key, fmt]) => {
                    const a = districtMetricLookup.get(pinnedUnits[0]!.code)?.[key] ?? null;
                    const b = pinnedUnits[1] ? (districtMetricLookup.get(pinnedUnits[1].code)?.[key] ?? null) : null;
                    const delta = a !== null && b !== null ? b - a : null;
                    return (
                      <tr key={key}>
                        <td className="py-2 pr-3 font-sans font-medium text-ink">{label}</td>
                        <td className="py-2 pr-3 text-ink">{a !== null ? fmt(a) : "NULL"}</td>
                        {pinnedUnits.length === 2 && (
                          <>
                            <td className="py-2 pr-3 text-ink">{b !== null ? fmt(b) : "NULL"}</td>
                            <td className="py-2 font-semibold text-brand-800">
                              {delta !== null ? `${delta >= 0 ? "+" : ""}${fmt(delta)}` : "—"}
                            </td>
                          </>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {urlState.viewMode === "3d" ? (
          <TerrainNotice
            terrain={terrain}
            exaggeration={verticalExaggeration}
            onExaggeration={setVerticalExaggeration}
          />
        ) : null}
        <p className="text-xs text-ink-muted" data-testid="map-attribution">
          {metadata?.attribution ?? admin?.attribution ?? "No basemap is configured. Administrative boundaries are shown on a neutral background."}
          {metadata && !metadata.government_certified
            ? " Boundaries are not government-certified."
            : ""}
          {choropleth ? ` Overlay: ${choropleth.sourceNote}.` : ""}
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
            <h2 id="district-list-heading" className="mb-2 text-sm font-semibold text-ink">
              Districts ({districts.length})
            </h2>
            <p className="mb-2 text-xs text-ink-muted">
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
            isPinnedForCompare={Boolean(selected && pinnedUnits.some((u) => u.code === selected.code))}
            onToggleCompare={toggleCompare}
          />
          {!selected && (
            <p className="text-sm text-ink-muted">Select a district from the list, search, or the map.</p>
          )}
        </div>
      )}
    </div>
  );
}
