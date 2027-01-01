"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Button } from "@astryxdesign/core/Button";

import { AstryxTheme } from "@/components/ui/AstryxTheme";
import { DemoBadge } from "@/components/ui/Badges";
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
import { useLocale } from "@/lib/i18n/LocaleContext";

import { AdminPicker } from "./AdminPicker";
import { AdminSearch } from "./AdminSearch";
import { ChoroplethLegend } from "./controls/ChoroplethLegend";
import { LevelSwitch } from "./controls/LevelSwitch";
import { MapBreadcrumb, type TrailStep } from "./controls/MapBreadcrumb";
import { MapTooltip } from "./controls/MapTooltip";
import { MetricSelector } from "./controls/MetricSelector";
import { formatPeriod, formatUnit, formatValue } from "./format";
import { isCountryCode, isCountrySelection } from "./geo-context";
import { resolveLevel } from "./hooks/mapLevel";
import { useMapMetric, useMetricCatalogue } from "./hooks/useMapMetric";
import { useThematic } from "./hooks/useThematic";
import { LayerPanel } from "./LayerPanel";
import { ComparePanel } from "./profile/ComparePanel";
import { ProfilePanel } from "./profile/ProfilePanel";
import { MapViewport } from "./MapViewport";
import {
  DEFAULT_SETTINGS,
  NO_METRIC,
  parseMapSearchParams,
  parseMapSettings,
  serializeMapSearchParams,
  togglePin,
  viewStateFromUrl,
  type MapSettings,
} from "./map-state";
import { TerrainNotice } from "./TerrainNotice";
import { ViewModeSwitch } from "./ViewModeSwitch";
import {
  BANGLADESH_BOUNDS,
  BANGLADESH_VIEW,
  type AdminMapLevel,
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

const DEFAULT_METRIC = "boro_yield";

/** Tiles of the boundary version in use. A version that is not served answers with an error. */
function tilesOfVersion(template: string, published: string | null | undefined, wanted: string | null): string {
  if (!wanted || !published || wanted === published) return template;
  return template.replace(/[^/]+\/\{z\}/, `${encodeURIComponent(wanted)}/{z}`);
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
  const [divisions, setDivisions] = useState<AdminUnit[]>([]);
  const [loadedUnit, setSelected] = useState<AdminUnit | null>(null);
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
  // Colouring reacts at once; the address follows. The router answers too late for a repaint.
  const [settings, setSettings] = useState<MapSettings>(() => parseMapSettings(searchParams ?? new URLSearchParams()));
  const settingsRef = useRef(settings);
  /** Settings sent to the address bar that have not come back yet. */
  const writtenSettings = useRef(new Set<string>());
  /** The newest query string written here or arrived from elsewhere. */
  const addressRef = useRef<string | null>(null);
  const adoptSettings = useCallback((next: MapSettings) => {
    writtenSettings.current.clear();
    settingsRef.current = next;
    setSettings(next);
  }, []);
  /** The unit that did not fit in the comparison. */
  const [refusedPin, setRefusedPin] = useState<string | null>(null);
  const [zoom, setZoom] = useState(urlState.zoom);
  const [pointer, setPointer] = useState<{ x: number; y: number } | null>(null);
  const { t, locale, formatPlaceName } = useLocale();
  const viewRef = useRef<MapViewState>(viewStateFromUrl(urlState));
  const replaceTimer = useRef<number | null>(null);
  /** A link to another page was clicked. Writing the camera now would cancel it while it loads. */
  const isLeaving = useRef(false);
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const link = e.target instanceof Element ? e.target.closest("a") : null;
      if (!link || link.target || link.hasAttribute("download") || e.metaKey || e.ctrlKey || e.shiftKey) return;
      if (link.origin !== window.location.origin || link.pathname === window.location.pathname) return;
      isLeaving.current = true;
      if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
    };
    const onPointerDown = () => {
      isLeaving.current = false;
    };
    document.addEventListener("click", onClick, true);
    document.addEventListener("pointerdown", onPointerDown, true);
    return () => {
      document.removeEventListener("click", onClick, true);
      document.removeEventListener("pointerdown", onPointerDown, true);
    };
  }, []);
  const selectedCodeRef = useRef<string | null>(null);
  const selectedVersionRef = useRef<string | null>(null);
  /** Counts choices of an area, so that an answer for an earlier choice is dropped. */
  const choiceRef = useRef(0);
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
  // A unit of other boundaries is not shown, even under the same code.
  const selected =
    loadedUnit && (!boundaryVersion || loadedUnit.boundary_version === boundaryVersion) ? loadedUnit : null;
  // The layer list only describes the boundaries published by default.
  const isDemo = districts[0]?.is_demo ?? admin?.is_demo ?? false;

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
        ...settingsRef.current,
      };
      const params = serializeMapSearchParams(merged);
      // Drawing makes the map report its view again. Writing the same address for that would draw
      // once more, without end, and each write cancels a link that was just clicked.
      if (params.toString() === addressRef.current) return;
      addressRef.current = params.toString();
      writtenSettings.current.add(JSON.stringify(settingsRef.current));
      const href = params.toString() ? `${pathname}?${params}` : pathname;
      router.replace(href, { scroll: false });
    },
    [pathname, router, urlState],
  );

  const changeSettings = useCallback(
    (change: Partial<MapSettings>) => {
      if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
      settingsRef.current = { ...settingsRef.current, ...change };
      setSettings(settingsRef.current);
      const { center, zoom: z, bearing, pitch } = viewRef.current;
      writeUrl({
        selectedCode: selectedCodeRef.current ?? urlState.selectedCode,
        viewMode: viewModeRef.current,
        center,
        zoom: z,
        bearing,
        pitch,
      });
    },
    [urlState.selectedCode, writeUrl],
  );

  const onTogglePin = (code: string) => {
    const pins = togglePin(settings.pins, code);
    setRefusedPin(pins ? null : code);
    if (pins) changeSettings({ pins });
  };

  useEffect(() => {
    const onHistory = () => adoptSettings(parseMapSettings(new URLSearchParams(window.location.search)));
    window.addEventListener("popstate", onHistory);
    return () => window.removeEventListener("popstate", onHistory);
  }, [adoptSettings]);

  // A link followed from the map itself changes the address without a history event. Addresses
  // written here also arrive, some after the next change was made, and must not undo it.
  useEffect(() => {
    const arrived = parseMapSettings(searchParams ?? new URLSearchParams());
    const key = JSON.stringify(arrived);
    addressRef.current = new URLSearchParams(searchParams ?? undefined).toString();
    if (key === JSON.stringify(settingsRef.current)) writtenSettings.current.clear();
    else if (!writtenSettings.current.has(key)) adoptSettings(arrived);
  }, [searchParams, adoptSettings]);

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
      const unitsOf = (level: AdminMapLevel) =>
        browserGet(
          `/admin-units${qs({ level, limit: 500, boundary_version: urlState.boundaryVersion ?? undefined })}`,
          pageEnvelope(adminUnitSchema),
        );
      const [metaRes, districtRes, divisionRes] = await Promise.all([
        browserGet("/spatial/layers/admin-boundaries/metadata", envelope(spatialLayerMetadataSchema)),
        unitsOf("district"),
        unitsOf("division"),
      ]);
      if (cancelled) return;
      if (metaRes.ok) setMetadata(metaRes.data.data);
      if (districtRes.ok) setDistricts(districtRes.data.data);
      else setLoadError(districtRes.message);
      // Only for Bangla names, so the map works without them.
      if (divisionRes.ok) setDivisions(divisionRes.data.data);
      const terrainRes = await browserGet("/spatial/terrain/status", envelope(terrainStatusSchema));
      if (!cancelled && terrainRes.ok) setTerrain(toTerrainDescriptor(terrainRes.data.data));
    })();
    return () => {
      cancelled = true;
    };
  }, [urlState.boundaryVersion]);

  const selectNational = useCallback(
    (opts?: { fit?: boolean }) => {
      choiceRef.current += 1;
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
      const choice = ++choiceRef.current;
      const result = await fetchAdminUnit(code, boundaryVersion);
      if (choice !== choiceRef.current) return;
      if ("error" in result) {
        setLoadError(result.error);
        return;
      }
      selectedCodeRef.current = result.unit.code;
      selectedVersionRef.current = result.unit.boundary_version;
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
    const isSameVersion = !boundaryVersion || selectedVersionRef.current === boundaryVersion;
    if (selectedCodeRef.current === code && isSameVersion) return;
    const choice = ++choiceRef.current;
    let cancelled = false;
    void fetchAdminUnit(code, boundaryVersion).then((result) => {
      if (cancelled || choice !== choiceRef.current) return;
      if ("error" in result) {
        setLoadError(result.error);
        return;
      }
      selectedCodeRef.current = result.unit.code;
      selectedVersionRef.current = result.unit.boundary_version;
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
            sourcePath:
              kind === "admin-boundaries"
                ? tilesOfVersion(template, layer.publication?.boundary_version, urlState.boundaryVersion)
                : template,
            datasetSlug: layer.dataset_slug ?? layer.slug,
            dataNature: "reference",
            isDemo: kind === "admin-boundaries" ? isDemo : layer.is_demo,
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
  }, [layers, isDemo, opacity, urlState.boundaryVersion, urlState.visibleLayers]);

  const onViewStateChange = useCallback(
    (next: MapViewState) => {
      viewRef.current = next;
      setZoom(next.zoom);
      if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
      if (isLeaving.current) return;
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
    choiceRef.current += 1;
    if (replaceTimer.current) window.clearTimeout(replaceTimer.current);
    setFitBounds(null);
    setTileError(null);
    setLoadError(null);
    setResetSignal((n) => n + 1);
    viewRef.current = BANGLADESH_VIEW;
    settingsRef.current = DEFAULT_SETTINGS;
    setSettings(DEFAULT_SETTINGS);
    setZoom(BANGLADESH_VIEW.zoom);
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
  const is3d = urlState.viewMode === "3d";

  const catalogue = useMetricCatalogue(compact ? null : boundaryVersion);
  const metrics = catalogue.data?.metrics ?? [];
  const wantedMetric = settings.metric ?? DEFAULT_METRIC;
  const metric =
    wantedMetric === NO_METRIC
      ? null
      : (metrics.find((m) => m.id === wantedMetric) ?? metrics.find((m) => m.id === DEFAULT_METRIC) ?? null);
  const period = settings.period && metric?.available_periods.includes(settings.period) ? settings.period : null;
  const level = resolveLevel({ manual: settings.level, zoom, levels: metric?.levels ?? null });
  const coloured = !is3d && level !== "division" ? metric : null;
  const mapped = useMapMetric(coloured?.id ?? null, level, period, boundaryVersion);

  const { classification, thematic } = useThematic(
    mapped.values,
    mapped.key,
    settings.classMethod,
    metric?.diverging ?? false,
  );

  const metricLabel = metric ? (locale === "bn" ? metric.label_bn : metric.label_en) : "";
  const shownPeriod = mapped.meta?.period ?? period ?? metric?.available_periods[0] ?? null;
  const periodLabel = shownPeriod ? formatPeriod(shownPeriod, locale, metric?.group) : "";
  const valueText = (code: string): string | undefined => {
    if (!mapped.values || !metric) return undefined;
    const value = mapped.values[code];
    return value == null ? t("mapNoData") : `${formatValue(value, locale)} ${formatUnit(metric.unit, locale)}`;
  };

  const notices: string[] = [];
  if (!compact && metric) {
    if (settings.metric && settings.metric !== metric.id) {
      notices.push(t("mapUnknownMetric", { id: settings.metric, metric: metricLabel }));
    } else if (settings.period && !period) {
      notices.push(t("mapUnknownPeriod", { period: settings.period, metric: metricLabel, latest: periodLabel }));
    }
  }
  const metricError = catalogue.error ?? (mapped.status === "error" ? mapped.error : null);
  if (metricError) notices.push(t("mapMetricsFailed", { message: metricError }));
  else if (mapped.error) notices.push(t("mapRefreshFailed", { message: mapped.error }));
  if (!compact && is3d) notices.push(t("map3dUncoloured"));
  else if (!compact && level === "division") notices.push(t("mapDivisionsUncoloured"));
  const lacksLevel = Boolean(coloured && !coloured.levels.includes(level as AdminMapLevel));

  const nameBnOf = (code: string | undefined) =>
    [...districts, ...divisions].find((u) => u.code === code)?.name_bn ?? null;
  const trail: TrailStep[] = [{ code: null, nameEn: t("mapCountry") }];
  if (selected) {
    const parent = selected.parent;
    const grandparent = districts.find((d) => d.code === parent?.code)?.parent;
    for (const up of [grandparent, parent]) if (up) trail.push({ code: up.code, nameEn: up.name_en, nameBn: nameBnOf(up.code) });
    trail.push({ code: selected.code, nameEn: selected.name_en, nameBn: selected.name_bn });
  }
  const hoveredName = hovered
    ? formatPlaceName(hovered.name ?? hovered.code, nameBnOf(hovered.code)).label
    : "";

  return (
    <div data-testid="national-map" className={
        compact
          ? "grid gap-4"
          : selected
            ? "grid gap-4 max-xl:pb-[55dvh] xl:grid-cols-[minmax(0,1fr)_26rem]"
            : "grid gap-4 xl:grid-cols-4"
      }
    >
      <div className={compact ? "" : selected ? "min-w-0" : "min-w-0 xl:col-span-3"}>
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
        {!compact && (
          <AstryxTheme>
            <div className="mb-3 space-y-2">
              <div className="flex flex-wrap items-end gap-3">
                <MetricSelector
                  metrics={metrics}
                  metric={metric}
                  period={shownPeriod}
                  isDisabled={is3d || metrics.length === 0}
                  onMetric={(id) => changeSettings({ metric: id, period: null })}
                  onPeriod={(next) => changeSettings({ period: next })}
                />
                {!is3d && (
                  <LevelSwitch
                    level={level}
                    isManual={settings.level !== null}
                    onChange={(next) => changeSettings({ level: next })}
                  />
                )}
              </div>
              <div role="status" className="space-y-1 text-sm text-slate-700">
                {notices.length > 0 && <p data-testid="map-colour-notice">{notices.join(" ")}</p>}
                {mapped.status === "loading" && <p>{t("mapLoadingValues")}</p>}
                {lacksLevel && (
                  <p className="flex flex-wrap items-center gap-2">
                    {t("mapLevelWithoutData", { metric: metricLabel })}
                    <Button
                      size="sm"
                      label={t("mapShowDistricts")}
                      onClick={() => changeSettings({ level: "district" })}
                    />
                  </p>
                )}
              </div>
              {selected && <MapBreadcrumb steps={trail} onSelect={(code) => void selectCode(code)} />}
            </div>
          </AstryxTheme>
        )}
        {!available && layers !== null && (
          <EmptyNotice>
            Administrative boundaries are not published for this deployment. Internal display
            requires an approved_internal publication; public deployments do not receive protected
            geometry.
          </EmptyNotice>
        )}

        <div className="relative">
          <div className={`relative ${compact ? "h-80" : "h-[60vh] min-h-80"}`} aria-busy={mapLoading}>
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
              level={compact ? undefined : level}
              selectedLevel={(selected?.level as AdminMapLevel | undefined) ?? null}
              thematic={thematic}
              fitBounds={fitBounds}
              resetSignal={resetSignal}
              verticalExaggeration={verticalExaggeration}
              terrain={terrain}
              boundaryVersion={boundaryVersion}
              onFeatureSelect={onFeatureSelect}
              onFeatureHover={(next, point) => {
                setHovered((now) => (now?.code === next?.code ? now : next));
                setPointer(next && point ? point : null);
              }}
              onViewStateChange={onViewStateChange}
              onLoad={() => setMapLoading(false)}
              onError={setTileError}
            />
            {!compact && !is3d && hovered && pointer && (
              <MapTooltip
                point={pointer}
                name={hoveredName}
                code={hovered.code}
                value={valueText(hovered.code)}
                detail={metric && coloured ? `${metricLabel} · ${periodLabel}` : undefined}
              />
            )}
          </div>
          {coloured && classification && (
            <AstryxTheme>
              <div className="mt-3 md:absolute md:bottom-3 md:left-3 md:mt-0 md:max-h-[calc(100%-1.5rem)] md:overflow-y-auto">
                <ChoroplethLegend
                  title={metricLabel}
                  subtitle={[
                    formatUnit(coloured.unit, locale),
                    mapped.meta?.period && formatPeriod(mapped.meta.period, locale, coloured.group),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                  classification={classification}
                  gaps={[{ label: t("mapNoData"), count: thematic?.noDataCodes.length ?? 0 }]}
                  method={settings.classMethod}
                  onMethod={(classMethod) => changeSettings({ classMethod })}
                >
                  {isDemo && (
                    <p className="mt-2">
                      <DemoBadge />
                    </p>
                  )}
                  <p className="mt-2 text-xs">{locale === "bn" ? coloured.note_bn : coloured.note_en}</p>
                  <p className="mt-1 line-clamp-2 text-xs" title={coloured.citation ?? undefined}>
                    {t("mapSource", { source: coloured.citation ?? coloured.dataset_slug })}
                  </p>
                </ChoroplethLegend>
              </div>
            </AstryxTheme>
          )}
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
        {!compact && settings.pins.length > 0 && (
          <ComparePanel codes={settings.pins} boundaryVersion={boundaryVersion} onRemove={onTogglePin} />
        )}
      </div>

      {!compact && (
        <div className="space-y-4">
          {selected && (
            <div>
              <ProfilePanel
                unit={selected}
                parentNameBn={nameBnOf(selected.parent?.code)}
                childUnits={childUnits}
                metadata={metadata}
                boundaryVersion={boundaryVersion}
                onClose={() => void selectCode(null)}
                onSelect={(code) => void selectCode(code)}
                compare={{
                  isPinned: settings.pins.includes(selected.code),
                  isFull: refusedPin === selected.code,
                  onToggle: () => onTogglePin(selected.code),
                }}
              />
            </div>
          )}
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
              valueText={mapped.values && level === "district" ? (code) => valueText(code) ?? "" : undefined}
            />
          </section>
          {!selected && (
            <p className="text-sm text-slate-600">Select a district from the list, search, or the map.</p>
          )}
        </div>
      )}
    </div>
  );
}
