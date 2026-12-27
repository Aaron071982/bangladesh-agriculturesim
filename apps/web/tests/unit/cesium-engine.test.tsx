import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CesiumEngine } from "@/features/map/engines/CesiumEngine";
import { BANGLADESH_VIEW } from "@/features/map/types";

const destroy = vi.fn();
const addEntity = vi.fn();
const flyTo = vi.fn(async () => undefined);
const cancelFlight = vi.fn();
const setView = vi.fn();

vi.mock("cesium/Build/Cesium/Widgets/widgets.css", () => ({}));
vi.mock("cesium", () => {
  class Viewer {
    scene = {
      globe: { baseColor: null, enableLighting: false, showGroundAtmosphere: false },
      fog: { enabled: true },
      requestRender() {},
    };
    camera = {
      setView,
      flyTo,
      cancelFlight,
      moveEnd: { addEventListener() {} },
      heading: 0,
      pitch: -1.57,
      roll: 0,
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
    dataSources = { removeAll() {}, add: async () => ({}) };
    entities = { add: addEntity, removeById() {} };
    selectedEntityChanged = { addEventListener() {} };
    resize() {}
    isDestroyed() {
      return false;
    }
    destroy = destroy;
  }
  return {
    Ion: { defaultAccessToken: "ion-default" },
    Viewer,
    EllipsoidTerrainProvider: class {},
    Color: { fromCssColorString: () => ({ withAlpha: () => ({}) }) },
    Cartesian3: { fromDegrees: () => ({}), fromDegreesArray: (v: number[]) => v },
    Cartographic: { fromDegrees: (lon: number, lat: number) => ({ longitude: lon, latitude: lat, height: 0 }) },
    Material: { fromType: () => ({}) },
    sampleTerrainMostDetailed: async (_provider: unknown, positions: { height: number }[]) =>
      positions.map((_, index) => ({ height: [992, -60, 30.6][index] ?? 0 })),
    Math: { toRadians: (d: number) => d, toDegrees: (d: number) => d },
    Rectangle: { fromDegrees: () => ({}) },
    GeoJsonDataSource: { load: async () => ({ name: "", entities: { values: [] } }) },
    UrlTemplateImageryProvider: class {},
    WebMercatorTilingScheme: class {},
    CesiumTerrainProvider: { fromUrl: async () => ({}) },
  };
});

describe("CesiumEngine", () => {
  afterEach(() => {
    destroy.mockClear();
    addEntity.mockClear();
    flyTo.mockClear();
    cancelFlight.mockClear();
    setView.mockClear();
    vi.unstubAllGlobals();
  });

  it("creates a viewer, clears the ion token, and destroys on unmount", async () => {
    class ResizeObserverMock {
      observe() {}
      disconnect() {}
      unobserve() {}
    }
    vi.stubGlobal("ResizeObserver", ResizeObserverMock);
    const { unmount, findByTestId } = render(
      <CesiumEngine viewState={BANGLADESH_VIEW} layers={[]} terrain={{ surface: "ellipsoid" }} />,
    );
    expect(await findByTestId("cesium-map")).toBeInTheDocument();
    await waitFor(() => {
      expect(window.CESIUM_BASE_URL).toBe("/cesium/");
    });
    const cesium = await import("cesium");
    expect(cesium.Ion.defaultAccessToken).toBe("");
    unmount();
    expect(destroy).toHaveBeenCalledTimes(1);
  });

  it("surfaces a labelled WebGL failure instead of a blank canvas", async () => {
    class ResizeObserverMock {
      observe() {}
      disconnect() {}
      unobserve() {}
    }
    vi.stubGlobal("ResizeObserver", ResizeObserverMock);
    const cesium = await import("cesium");
    const spy = vi.spyOn(cesium, "Viewer").mockImplementation(() => {
      throw new Error("WebGL not available");
    });
    render(<CesiumEngine viewState={BANGLADESH_VIEW} layers={[]} terrain={{ surface: "ellipsoid" }} />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/WebGL\/Cesium failed to initialise/i);
    spy.mockRestore();
  });

  it("labels real terrain only after a child tile is received", async () => {
    class ResizeObserverMock {
      observe() {}
      disconnect() {}
      unobserve() {}
    }
    vi.stubGlobal("ResizeObserver", ResizeObserverMock);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/layer.json")) {
          return new Response(
            JSON.stringify({
              format: "heightmap-1.0",
              bounds: [92.01, 21.13, 92.73, 22.4],
              available: [[{ startX: 1, startY: 0, endX: 1, endY: 0 }]],
            }),
            { status: 200 },
          );
        }
        if (url.endsWith(".terrain")) {
          return new Response(new Uint8Array(64), { status: 200 });
        }
        return new Response("missing", { status: 404 });
      }),
    );
    render(
      <CesiumEngine
        viewState={BANGLADESH_VIEW}
        layers={[]}
        terrain={{ surface: "dem", providerUrl: "/spatial/terrain/pilot-v1" }}
      />,
    );
    const node = await screen.findByTestId("cesium-map");
    await waitFor(() => {
      expect(node).toHaveAttribute("data-terrain-state", "real");
    });
    expect(node).toHaveAttribute("data-terrain-coverage", "92.01,21.13,92.73,22.4");
    await waitFor(() => {
      expect(node).toHaveAttribute("data-terrain-samples", "992.00,-60.00,30.60");
    });
    expect(node).toHaveAttribute("data-terrain-exaggeration", "1");
    expect(addEntity).toHaveBeenCalledWith(
      expect.objectContaining({
        id: "bdtwin-terrain-coverage",
        polyline: expect.objectContaining({
          positions: [92.01, 21.13, 92.73, 21.13, 92.73, 22.4, 92.01, 22.4, 92.01, 21.13],
        }),
      }),
    );
  });

  it("draws no coverage outline when layer.json declares whole-world bounds", async () => {
    class ResizeObserverMock {
      observe() {}
      disconnect() {}
      unobserve() {}
    }
    vi.stubGlobal("ResizeObserver", ResizeObserverMock);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/layer.json")) {
          return new Response(
            JSON.stringify({
              format: "heightmap-1.0",
              bounds: [-180, -90, 180, 90],
              available: [[{ startX: 0, startY: 0, endX: 1, endY: 0 }]],
            }),
            { status: 200 },
          );
        }
        return new Response(new Uint8Array(64), { status: 200 });
      }),
    );
    render(
      <CesiumEngine
        viewState={BANGLADESH_VIEW}
        layers={[]}
        terrain={{ surface: "dem", providerUrl: "/spatial/terrain/world-v1" }}
      />,
    );
    const node = await screen.findByTestId("cesium-map");
    await waitFor(() => {
      expect(node).toHaveAttribute("data-terrain-state", "real");
    });
    expect(node).not.toHaveAttribute("data-terrain-coverage");
    expect(addEntity).not.toHaveBeenCalled();
  });

  it("reverts to the labelled ellipsoid when terrain tiles fail", async () => {
    class ResizeObserverMock {
      observe() {}
      disconnect() {}
      unobserve() {}
    }
    vi.stubGlobal("ResizeObserver", ResizeObserverMock);
    const onError = vi.fn();
    vi.stubGlobal("fetch", vi.fn(async () => new Response("no", { status: 404 })));
    render(
      <CesiumEngine
        viewState={BANGLADESH_VIEW}
        layers={[]}
        terrain={{ surface: "dem", providerUrl: "/spatial/terrain/missing" }}
        onError={onError}
      />,
    );
    const node = await screen.findByTestId("cesium-map");
    await waitFor(() => {
      expect(node).toHaveAttribute("data-terrain-state", "error");
    });
    expect(onError).toHaveBeenCalled();
  });

  it("keeps an explicit oblique camera instead of framing the district rectangle", async () => {
    class ResizeObserverMock {
      observe() {}
      disconnect() {}
      unobserve() {}
    }
    vi.stubGlobal("ResizeObserver", ResizeObserverMock);
    render(
      <CesiumEngine
        viewState={{
          center: [92.6093, 21.7193],
          zoom: 12.18,
          bearing: 0,
          pitch: 48,
          heightMeters: 8000,
        }}
        fitBounds={[92.01, 21.13, 92.73, 22.4]}
        layers={[]}
        terrain={{ surface: "ellipsoid" }}
      />,
    );
    await waitFor(() => {
      expect(cancelFlight).toHaveBeenCalled();
    });
    expect(flyTo).not.toHaveBeenCalled();
    expect(setView).toHaveBeenCalled();
  });
});
