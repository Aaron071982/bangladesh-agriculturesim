import { act, render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MapLibreEngine } from "@/features/map/engines/MapLibreEngine";
import type { MapEngineProps, MapLayerDescriptor } from "@/features/map/types";

/** Keeps sources, layers and feature state like the real map, and fires `load` when told to. */
const fake = vi.hoisted(() => {
  class FakeMap {
    styleLoaded = false;
    sources = new Map<string, object>();
    layers = new Map<string, object>();
    state = new Map<string, object>();
    listeners: [string, (e?: unknown) => void][] = [];
    constructor() {
      fake.map = this;
    }
    on(type: string, a: unknown, b?: unknown) {
      if (!b) this.listeners.push([type, a as () => void]);
    }
    once(type: string, run: () => void) {
      this.listeners.push([type, run]);
    }
    off(type: string, run: unknown) {
      this.listeners = this.listeners.filter(([t, r]) => t !== type || r !== run);
    }
    fire(type: string) {
      for (const [t, run] of [...this.listeners]) if (t === type) run();
    }
    isStyleLoaded() {
      return this.styleLoaded;
    }
    addSource(id: string, source: object) {
      if (this.sources.has(id)) throw new Error(`duplicate source ${id}`);
      this.sources.set(id, source);
    }
    getSource(id: string) {
      return this.sources.get(id);
    }
    removeSource(id: string) {
      this.sources.delete(id);
    }
    addLayer(layer: { id: string }) {
      this.layers.set(layer.id, layer);
    }
    getLayer(id: string) {
      return this.layers.get(id);
    }
    removeLayer(id: string) {
      this.layers.delete(id);
    }
    setFeatureState({ id }: { id: string }, state: object) {
      this.state.set(id, state);
    }
    removeFeatureState() {
      this.state.clear();
    }
    hasImage() {
      return true;
    }
    getCanvas() {
      return { style: {} };
    }
    addControl() {}
    moveLayer() {}
    setFilter() {}
    setLayoutProperty() {}
    resize() {}
    remove() {}
  }
  return { map: null as unknown as FakeMap, FakeMap };
});
vi.mock("maplibre-gl", () => ({
  default: { Map: fake.FakeMap, NavigationControl: class {}, AttributionControl: class {}, addProtocol() {} },
}));

const admin = {
  id: "admin-boundaries",
  kind: "admin-boundaries",
  sourcePath: "/spatial/tiles/admin-boundaries/v1/{z}/{x}/{y}",
  visible: true,
  opacity: 1,
} as MapLayerDescriptor;
const props = {
  viewState: { center: [90, 24], zoom: 6, bearing: 0, pitch: 0 },
  layers: [],
  level: "district",
} satisfies MapEngineProps;
const thematic = { key: "a", colorByCode: { D1: "#123456" }, noDataCodes: [], uncertainCodes: [] };

describe("MapLibreEngine start-up", () => {
  beforeEach(() => vi.stubGlobal("ResizeObserver", undefined));

  it.each([
    ["before the style is ready", false],
    ["after the style is ready but before the load event", true],
  ])("keeps the level sources when the layers arrive %s", (_when, styleLoaded) => {
    const { rerender } = render(<MapLibreEngine {...props} />);
    fake.map.styleLoaded = styleLoaded;
    rerender(<MapLibreEngine {...props} layers={[admin]} thematic={thematic} />);
    act(() => fake.map.fire("load"));
    expect([...fake.map.sources.keys()].sort()).toEqual(["admin-district", "admin-division"]);
    expect(fake.map.state.get("D1")).toMatchObject({ color: "#123456" });
  });

  it("applies the newest colours when they change before the load event", () => {
    const { rerender } = render(<MapLibreEngine {...props} layers={[admin]} />);
    fake.map.styleLoaded = true;
    rerender(<MapLibreEngine {...props} layers={[admin]} thematic={thematic} />);
    act(() => fake.map.fire("load"));
    expect(fake.map.state.get("D1")).toMatchObject({ color: "#123456" });
  });

  it("keeps the plain admin layers of a map without levels", () => {
    const { rerender } = render(<MapLibreEngine {...props} level={undefined} />);
    fake.map.styleLoaded = true;
    rerender(<MapLibreEngine {...props} level={undefined} layers={[admin]} />);
    act(() => fake.map.fire("load"));
    expect(fake.map.layers.has("admin-fill")).toBe(true);
  });
});
