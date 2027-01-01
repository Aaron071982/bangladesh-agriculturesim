import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MAP_ENGINES } from "@/features/map/engines";
import { MapViewport } from "@/features/map/MapViewport";
import { NationalMap } from "@/features/map/NationalMap";
import { ProfilePanel } from "@/features/map/profile/ProfilePanel";
import { BANGLADESH_VIEW } from "@/features/map/types";
import type { AdminUnit, SpatialLayer, SpatialLayerMetadata } from "@/lib/api/schemas";

const replace = vi.fn();
const searchParamsRef = { current: new URLSearchParams() };

vi.mock("next/navigation", () => ({
  usePathname: () => "/map",
  useRouter: () => ({ replace, push: vi.fn(), back: vi.fn() }),
  useSearchParams: () => searchParamsRef.current,
}));

vi.mock("maplibre-gl/dist/maplibre-gl.css", () => ({}));
vi.mock("cesium/Build/Cesium/Widgets/widgets.css", () => ({}));
vi.mock("cesium", () => {
  class Viewer {
    scene = {
      globe: { baseColor: null, enableLighting: false, showGroundAtmosphere: false },
      fog: { enabled: true },
      requestRender() {},
    };
    camera = {
      setView() {},
      flyTo: async () => undefined,
      moveEnd: { addEventListener() {} },
      heading: 0,
      pitch: -1.57,
      positionCartographic: { longitude: 0, latitude: 0, height: 1e6 },
    };
    imageryLayers = {
      length: 0,
      get() {
        return null;
      },
      addImageryProvider() {
        return { alpha: 1 };
      },
      remove() {},
    };
    dataSources = {
      removeAll() {},
      add: async () => ({}),
    };
    entities = { add() {}, removeById() {} };
    selectedEntityChanged = { addEventListener() {} };
    resize() {}
    isDestroyed() {
      return false;
    }
    destroy() {}
  }
  return {
    Ion: { defaultAccessToken: "ion-default" },
    Viewer,
    EllipsoidTerrainProvider: class {},
    Color: { fromCssColorString: () => ({ withAlpha: () => ({}) }) },
    Cartesian3: { fromDegrees: () => ({}), fromDegreesArray: () => [] },
    Cartographic: { fromDegrees: () => ({ height: 0 }) },
    Material: { fromType: () => ({}) },
    sampleTerrainMostDetailed: async () => [],
    Math: { toRadians: (d: number) => d, toDegrees: (d: number) => d },
    Rectangle: { fromDegrees: () => ({}) },
    GeoJsonDataSource: { load: async () => ({ name: "", entities: { values: [] } }) },
    UrlTemplateImageryProvider: class {},
    WebMercatorTilingScheme: class {},
    CesiumTerrainProvider: { fromUrl: async () => ({}) },
  };
});

vi.mock("maplibre-gl", () => {
  class Map {
    addControl() {}
    addSource() {}
    addLayer() {}
    moveLayer() {}
    resize() {}
    getSource() {
      return undefined;
    }
    getLayer() {
      return true;
    }
    removeLayer() {}
    removeSource() {}
    setFilter() {}
    hasImage() {
      return true;
    }
    addImage() {}
    setFeatureState() {}
    removeFeatureState() {}
    setPaintProperty() {}
    setLayoutProperty() {}
    fitBounds() {}
    flyTo() {}
    jumpTo() {}
    getCenter() {
      return { lng: 90.35, lat: 23.68 };
    }
    getZoom() {
      return 6;
    }
    getBearing() {
      return 0;
    }
    getPitch() {
      return 0;
    }
    isStyleLoaded() {
      return true;
    }
    once(_event: string, cb: () => void) {
      cb();
    }
    on(event: string, cb: () => void) {
      if (event === "load") cb();
    }
    off() {}
    remove() {}
    getCanvas() {
      return { style: { cursor: "" } };
    }
    queryRenderedFeatures() {
      return [];
    }
  }
  return {
    default: { Map, NavigationControl: class {}, AttributionControl: class {} },
    Map,
    NavigationControl: class {},
    AttributionControl: class {},
  };
});

const meta = { request_id: "r", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };

const district: AdminUnit = {
  code: "DEMO-A1",
  name_en: "DEMO District A1",
  name_bn: null,
  name_bn_available: false,
  level: "district",
  parent: { code: "DEMO-A", name_en: "DEMO Division A", level: "division" },
  boundary_version: "demo-grid-v1",
  has_geometry: true,
  children_count: 2,
  is_demo: true,
  entity_id: 1,
  bbox: [89, 23, 90, 24],
  centroid: [89.5, 23.5],
  codes: [{ system: "demo", code: "DEMO-A1", is_primary: true }],
  aliases: [],
};

const child: AdminUnit = {
  ...district,
  code: "DEMO-A1-1",
  name_en: "DEMO Upazila A1-1",
  level: "upazila",
  parent: { code: "DEMO-A1", name_en: "DEMO District A1", level: "district" },
  children_count: 0,
};

const layer = {
  slug: "admin-boundaries",
  name: "Administrative boundaries",
  description: null,
  kind: "vector",
  category: "administrative",
  available: true,
  availability: "served",
  visibility_default: true,
  opacity_default: 1,
  legend: null,
  intended_use: null,
  limitations: null,
  attribution: "OCHA COD-AB attribution",
  planned_source: null,
  access_classification: "open" as const,
  dataset_slug: "demo-admin-boundaries",
  is_demo: true,
  publication: {
    version: "demo-grid-v1",
    audience: "internal",
    status: "active",
    boundary_version: "demo-grid-v1",
    tile_template: "/spatial/tiles/admin-boundaries/demo-grid-v1/{z}/{x}/{y}",
  },
  min_zoom: 0,
  max_zoom: 14,
  supports_3d: false,
  sort_order: 1,
  temporal_type: "static",
  reference_date: null,
  observation_start: null,
  observation_end: null,
  update_frequency: "static administrative release",
  available_timestamps: null,
} satisfies SpatialLayer;

const layerMeta: SpatialLayerMetadata = {
  ...layer,
  source_publisher: "Project fixture",
  source_organization: null,
  source_url: null,
  license_name: "Project internal",
  license_url: null,
  license_status: "unverified",
  retrieved_at: null,
  publication_date: null,
  checksum_sha256: null,
  crs: "EPSG:4326",
  processing_version: null,
  geographic_coverage: null,
  temporal_start: null,
  temporal_end: null,
  commercial_use: null,
  redistribution: null,
  quality_status: null,
  government_certified: false,
  processing_history: null,
  class_histogram: null,
  raster_resolution: null,
  feature_count: null,
  clip_boundary_version: null,
};

function jsonResponse(data: unknown) {
  return new Response(JSON.stringify(data), { status: 200, headers: { "content-type": "application/json" } });
}

describe("map viewport", () => {
  it("lazily loads the placeholder engine when requested", async () => {
    render(<MapViewport engine="placeholder" viewState={BANGLADESH_VIEW} layers={[]} />);
    expect(await screen.findByTestId("map-placeholder")).toHaveTextContent("No geography is drawn");
  });

  it("loads the MapLibre engine by default", async () => {
    render(<MapViewport viewState={BANGLADESH_VIEW} layers={[]} />);
    expect(await screen.findByTestId("maplibre-map", {}, { timeout: 4000 })).toBeInTheDocument();
  });

  it("lazily loads the Cesium engine when requested", async () => {
    render(<MapViewport engine="cesium" viewState={BANGLADESH_VIEW} layers={[]} />);
    expect(await screen.findByTestId("cesium-map", {}, { timeout: 4000 })).toBeInTheDocument();
  });

  it("marks MapLibre and Cesium available", () => {
    expect(MAP_ENGINES.maplibre.available).toBe(true);
    expect(MAP_ENGINES.cesium.available).toBe(true);
  });
});

describe("district drawer", () => {
  it("shows identity, upazilas and boundary provenance before any figures", async () => {
    render(
      <ProfilePanel
        unit={district}
        childUnits={[child]}
        metadata={layerMeta}
        boundaryVersion={null}
        onClose={() => undefined}
        onSelect={() => undefined}
      />,
    );
    expect(screen.getByTestId("district-drawer")).toHaveTextContent("DEMO District A1");
    expect(screen.getByRole("button", { name: "DEMO Division A" })).toBeInTheDocument();
    expect(screen.getByText(/demo: DEMO-A1/)).toBeInTheDocument();
    expect(screen.getByTestId("unavailable-translation")).toHaveTextContent("Bangla");
    expect(screen.getByText("DEMO Upazila A1-1")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("tab", { name: "Sources" }));
    expect(screen.getByTestId("source-citation")).toHaveTextContent("Not government-certified");
  });
});

describe("national map", () => {
  beforeEach(() => {
    replace.mockReset();
    searchParamsRef.current = new URLSearchParams();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/spatial/layers")) {
          return jsonResponse({
            data: [
              layer,
              {
                ...layer,
                slug: "rivers",
                name: "Rivers (HydroRIVERS)",
                kind: "vector",
                category: "hydrology",
                available: false,
                availability: "planned",
                visibility_default: false,
                publication: null,
                attribution: null,
                planned_source: "WWF HydroSHEDS HydroRIVERS v1.0",
              },
              {
                ...layer,
                slug: "land-cover",
                name: "Land cover (ESA WorldCover 2021)",
                kind: "raster",
                category: "land_cover",
                available: false,
                availability: "planned",
                visibility_default: false,
                opacity_default: 0.7,
                publication: null,
                temporal_type: "reference_year",
                reference_date: "2021-12-31",
                observation_start: "2021-01-01",
                observation_end: "2021-12-31",
                legend: [{ value: 40, label: "Cropland", color: "#f096ff" }],
              },
            ],
            meta,
          });
        }
        if (url.includes("/spatial/layers/admin-boundaries/metadata")) {
          return jsonResponse({ data: layerMeta, meta });
        }
        if (url.includes("/admin-units?") && url.includes("level=district")) {
          return jsonResponse({ data: [district], meta: { ...meta, total: 1, limit: 500, offset: 0 } });
        }
        if (url.includes("/admin-units/DEMO-A1/children")) {
          return jsonResponse({ data: [child], meta: { ...meta, total: 1, limit: 500, offset: 0 } });
        }
        if (url.includes("/admin-units/DEMO-A1")) {
          return jsonResponse({ data: district, meta });
        }
        if (url.includes("/spatial/terrain/status")) {
          return jsonResponse({
            data: {
              slug: "terrain",
              surface: "ellipsoid",
              available: false,
              is_preview: false,
              provider_url: null,
              version: null,
              vertical_datum: null,
              resolution: null,
              coverage: null,
              attribution: null,
              limitations: null,
              quality_status: null,
              publication_status: null,
              scientific_limitations: "Not flood depth.",
            },
            meta,
          });
        }
        if (url.includes("/spatial/admin/search")) {
          return jsonResponse({
            data: [
              {
                code: "DEMO-A1",
                name_en: "DEMO District A1",
                name_bn: null,
                name_bn_available: false,
                level: "district",
                parent: district.parent,
                boundary_version: "demo-grid-v1",
                matched_on: "name_en",
                matched_value: "DEMO District A1",
                is_demo: true,
              },
            ],
            meta: { ...meta, total: 1, limit: 20, offset: 0 },
          });
        }
        return new Response(JSON.stringify({ error: { code: "not_found", message: url, details: [], request_id: null } }), {
          status: 404,
        });
      }),
    );
  });

  it("initialises the map, lists districts, and opens the drawer from the keyboard list", async () => {
    const user = userEvent.setup();
    render(<NationalMap />);
    expect(await screen.findByTestId("national-map")).toBeInTheDocument();
    expect(await screen.findByTestId("maplibre-map", {}, { timeout: 4000 })).toBeInTheDocument();
    await user.click(await screen.findByRole("option", { name: /DEMO District A1/ }));
    expect(await screen.findByTestId("district-drawer")).toHaveTextContent("DEMO District A1");
    expect(screen.getByText("DEMO Upazila A1-1")).toBeInTheDocument();
  });

  it("searches and selects a district from the combobox", async () => {
    const user = userEvent.setup();
    render(<NationalMap />);
    const input = await screen.findByRole("combobox", { name: "Search administrative units" });
    await user.type(input, "District A1");
    const option = await screen.findByRole("option", { name: /DEMO District A1/ });
    await user.click(option);
    expect(await screen.findByTestId("district-drawer")).toBeInTheDocument();
  });

  it("resets selection with the reset control", async () => {
    const user = userEvent.setup();
    render(<NationalMap />);
    await user.click(await screen.findByRole("option", { name: /DEMO District A1/ }));
    expect(await screen.findByTestId("district-drawer")).toBeInTheDocument();
    await user.click(screen.getByTestId("reset-map"));
    await waitFor(() => expect(screen.queryByTestId("district-drawer")).not.toBeInTheDocument());
  });

  it("writes mode=3d without dropping the selected district", async () => {
    const user = userEvent.setup();
    render(<NationalMap />);
    await user.click(await screen.findByRole("option", { name: /DEMO District A1/ }));
    expect(await screen.findByTestId("district-drawer")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "3D" }));
    await waitFor(() => {
      const href = String(replace.mock.calls.at(-1)?.[0] ?? "");
      expect(href).toMatch(/mode=3d/);
      expect(href).toMatch(/unit=DEMO-A1/);
    });
    expect(screen.getByTestId("district-drawer")).toHaveTextContent("DEMO District A1");
  });

  it("credits the boundary source once in the map attribution", async () => {
    render(<NationalMap />);
    const attribution = await screen.findByTestId("map-attribution");
    await waitFor(() => expect(attribution).toHaveTextContent("OCHA COD-AB attribution"));
    expect(attribution.textContent?.match(/OCHA COD-AB attribution/g)).toHaveLength(1);
  });

  it("shows an empty-data state when the layer is unpublished", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).endsWith("/spatial/layers")) {
          return jsonResponse({ data: [{ ...layer, available: false, availability: "unpublished", publication: null }], meta });
        }
        return jsonResponse({ data: [], meta });
      }),
    );
    render(<NationalMap />);
    expect(await screen.findByText(/not published for this deployment/)).toBeInTheDocument();
  });

  it("loads the national view with unit=BGD without admin lookup or ErrorNotice", async () => {
    searchParamsRef.current = new URLSearchParams("unit=BGD");
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/spatial/layers")) {
        return jsonResponse({ data: [layer], meta });
      }
      if (url.includes("/spatial/layers/admin-boundaries/metadata")) {
        return jsonResponse({ data: layerMeta, meta });
      }
      if (url.includes("/admin-units?") && url.includes("level=district")) {
        return jsonResponse({ data: [district], meta: { ...meta, total: 1, limit: 500, offset: 0 } });
      }
      if (url.includes("/spatial/terrain/status")) {
        return jsonResponse({
          data: {
            slug: "terrain",
            surface: "ellipsoid",
            available: false,
            is_preview: false,
            provider_url: null,
            version: null,
            vertical_datum: null,
            resolution: null,
            coverage: null,
            attribution: null,
            limitations: null,
            quality_status: null,
            publication_status: null,
            scientific_limitations: "Not flood depth.",
          },
          meta,
        });
      }
      return new Response(
        JSON.stringify({ error: { code: "not_found", message: url, details: [], request_id: null } }),
        { status: 404 },
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<NationalMap />);
    expect(await screen.findByTestId("maplibre-map", {}, { timeout: 4000 })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("option", { name: /DEMO District A1/ })).toBeInTheDocument());
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/admin-units/BGD"))).toBe(false);
    expect(screen.queryByText(/Administrative unit 'BGD' not found/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Could not load the national map/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("district-drawer")).not.toBeInTheDocument();
  });

  it("shows an error for invalid administrative identifiers", async () => {
    searchParamsRef.current = new URLSearchParams("unit=NOT-A-UNIT");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/spatial/layers")) {
          return jsonResponse({ data: [layer], meta });
        }
        if (url.includes("/spatial/layers/admin-boundaries/metadata")) {
          return jsonResponse({ data: layerMeta, meta });
        }
        if (url.includes("/admin-units?") && url.includes("level=district")) {
          return jsonResponse({ data: [district], meta: { ...meta, total: 1, limit: 500, offset: 0 } });
        }
        if (url.includes("/spatial/terrain/status")) {
          return jsonResponse({
            data: {
              slug: "terrain",
              surface: "ellipsoid",
              available: false,
              is_preview: false,
              provider_url: null,
              version: null,
              vertical_datum: null,
              resolution: null,
              coverage: null,
              attribution: null,
              limitations: null,
              quality_status: null,
              publication_status: null,
              scientific_limitations: "Not flood depth.",
            },
            meta,
          });
        }
        if (url.includes("/admin-units/NOT-A-UNIT")) {
          return new Response(
            JSON.stringify({
              error: {
                code: "not_found",
                message: "Administrative unit 'NOT-A-UNIT' not found in boundary version 'demo-grid-v1'.",
                details: [],
                request_id: null,
              },
            }),
            { status: 404, headers: { "content-type": "application/json" } },
          );
        }
        return new Response(JSON.stringify({ error: { code: "not_found", message: url, details: [], request_id: null } }), {
          status: 404,
        });
      }),
    );

    render(<NationalMap />);
    expect(await screen.findByText(/Administrative unit 'NOT-A-UNIT' not found/)).toBeInTheDocument();
  });

  it("offers a one-click Return to 2D map fallback when 3D terrain tiles fail", async () => {
    searchParamsRef.current = new URLSearchParams("mode=3d&unit=DEMO-A1");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/spatial/layers")) {
          return jsonResponse({ data: [layer], meta });
        }
        if (url.includes("/spatial/layers/admin-boundaries/metadata")) {
          return jsonResponse({ data: layerMeta, meta });
        }
        if (url.includes("/admin-units?") && url.includes("level=district")) {
          return jsonResponse({ data: [district], meta: { ...meta, total: 1, limit: 500, offset: 0 } });
        }
        if (url.includes("/admin-units/DEMO-A1")) {
          return jsonResponse({ data: district, meta });
        }
        if (url.includes("/spatial/terrain/status")) {
          return jsonResponse({
            data: {
              slug: "terrain",
              surface: "preview",
              available: true,
              is_preview: true,
              provider_url: "/spatial/terrain/bandarban-2024-1-v2",
              version: "bandarban-2024-1-v2",
              vertical_datum: "WGS84 ellipsoid",
              resolution: "30 m",
              coverage: "Bandarban",
              attribution: "Copernicus DEM",
              limitations: "DSM",
              quality_status: "passed",
              publication_status: "published",
              scientific_limitations: "Not flood depth.",
            },
            meta,
          });
        }
        return new Response("unavailable", { status: 503 });
      }),
    );

    const user = userEvent.setup();
    render(<NationalMap />);
    const fallbackAlert = await screen.findByTestId("map-fallback-alert");
    expect(fallbackAlert).toHaveTextContent(/3D view \/ tile fallback/);
    const returnBtn = screen.getByTestId("fallback-to-2d");
    await user.click(returnBtn);
    await waitFor(() => {
      const href = String(replace.mock.calls.at(-1)?.[0] ?? "");
      expect(href).not.toMatch(/mode=3d/);
    });
  });
});
