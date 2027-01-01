import { beforeEach, describe, expect, it } from "vitest";

import {
  applyThematic,
  ensureLevelSource,
  levelFillLayer,
  levelSource,
  showLevel,
  type AdminMap,
  type ThematicLayer,
} from "@/features/map/engines/adminLayers";

type Layer = { id: string; type: string; source: string; paint?: Record<string, unknown>; layout?: Record<string, unknown> };
type FeatureState = Record<string, unknown>;

class FakeMap {
  sources = new Map<string, { tiles: string[] }>();
  layers = new Map<string, Layer>();
  images = new Map<string, { data: Uint8Array }>();
  states = new Map<string, Map<string, FeatureState>>();
  setTilesCalls = 0;

  getSource(id: string) {
    const source = this.sources.get(id);
    return source && { ...source, setTiles: (tiles: string[]) => { this.setTilesCalls += 1; source.tiles = tiles; } };
  }
  addSource(id: string, spec: { tiles: string[] }) {
    if (this.sources.has(id)) throw new Error(`source ${id} exists`);
    this.sources.set(id, { tiles: spec.tiles });
  }
  getLayer(id: string) { return this.layers.get(id); }
  addLayer(layer: Layer) {
    if (!this.sources.has(layer.source)) throw new Error(`no source ${layer.source}`);
    this.layers.set(layer.id, { ...layer, layout: { ...layer.layout } });
  }
  setLayoutProperty(id: string, name: string, value: unknown) {
    this.layers.get(id)!.layout![name] = value;
  }
  hasImage(id: string) { return this.images.has(id); }
  addImage(id: string, image: { data: Uint8Array }) { this.images.set(id, image); }
  setFeatureState({ source, id }: { source: string; id: string }, state: FeatureState) {
    if (!this.sources.has(source)) throw new Error(`no source ${source}`);
    const units = this.states.get(source) ?? new Map<string, FeatureState>();
    this.states.set(source, units.set(id, { ...units.get(id), ...state }));
  }
  removeFeatureState({ source, id }: { source: string; id?: string }) {
    if (!this.sources.has(source)) throw new Error(`no source ${source}`);
    if (id === undefined) this.states.delete(source);
    else this.states.get(source)?.delete(id);
  }
}

const TEMPLATE = "/spatial/tiles/admin-boundaries/v9/{z}/{x}/{y}";
const thematic = (over: Partial<ThematicLayer> = {}): ThematicLayer => ({
  key: "v9|boro_yield|district|2023-24",
  colorByCode: { A: "#111111", B: "#222222" },
  noDataCodes: ["C"],
  uncertainCodes: ["B"],
  ...over,
});

describe("admin level layers", () => {
  let fake: FakeMap;
  let map: AdminMap;
  const stateOf = (code: string) => fake.states.get(levelSource("district"))?.get(code);

  beforeEach(() => {
    fake = new FakeMap();
    map = fake as unknown as AdminMap;
  });

  it("asks the tile server for one level", () => {
    ensureLevelSource(map, "upazila", TEMPLATE);
    expect([...fake.sources.keys()]).toEqual([levelSource("upazila")]);
    expect(fake.sources.get(levelSource("upazila"))!.tiles[0]).toMatch(
      /\/api\/v1\/spatial\/tiles\/admin-boundaries\/v9\/\{z\}\/\{x\}\/\{y\}\?level=upazila$/,
    );
  });

  it("gives each unit a colour, a no-data mark or an uncertain mark", () => {
    ensureLevelSource(map, "district", TEMPLATE);
    applyThematic(map, "district", thematic());
    expect(stateOf("A")).toEqual({ color: "#111111", noData: false, uncertain: false });
    expect(stateOf("B")).toEqual({ color: "#222222", noData: false, uncertain: true });
    expect(stateOf("C")).toEqual({ noData: true, uncertain: false });
  });

  it("clears units that the new data does not mention", () => {
    ensureLevelSource(map, "district", TEMPLATE);
    applyThematic(map, "district", thematic());
    applyThematic(map, "district", thematic({ colorByCode: { A: "#333333" }, noDataCodes: [], uncertainCodes: [] }));
    expect(stateOf("A")).toEqual({ color: "#333333", noData: false, uncertain: false });
    expect(stateOf("B")).toBeUndefined();
    expect(stateOf("C")).toBeUndefined();
    applyThematic(map, "district", null);
    expect(stateOf("A")).toBeUndefined();
  });

  it("does not reload tiles when the metric changes", () => {
    ensureLevelSource(map, "district", TEMPLATE);
    applyThematic(map, "district", thematic());
    ensureLevelSource(map, "district", TEMPLATE);
    applyThematic(map, "district", thematic({ key: "other" }));
    expect(fake.setTilesCalls).toBe(0);
    ensureLevelSource(map, "district", TEMPLATE.replace("v9", "v10"));
    expect(fake.setTilesCalls).toBe(1);
  });

  it("waits for the source, then applies the state", () => {
    applyThematic(map, "district", thematic());
    expect(fake.states.size).toBe(0);
    ensureLevelSource(map, "district", TEMPLATE);
    applyThematic(map, "district", thematic());
    expect(stateOf("A")).toBeDefined();
  });

  it("marks no data and uncertainty with two different patterns driven by feature state", () => {
    ensureLevelSource(map, "district", TEMPLATE);
    const hatches = [...fake.layers.values()].filter((l) => l.paint?.["fill-pattern"]);
    expect(hatches).toHaveLength(2);
    const images = hatches.map((l) => fake.images.get(l.paint!["fill-pattern"] as string)!);
    expect(Array.from(images[0]!.data)).not.toEqual(Array.from(images[1]!.data));
    expect(hatches.map((l) => JSON.stringify(l.paint!["fill-opacity"])).sort()).toEqual([
      expect.stringContaining('["feature-state","noData"]'),
      expect.stringContaining('["feature-state","uncertain"]'),
    ]);
  });

  it("shows one level, outlined by its parent level", () => {
    for (const level of ["division", "district", "upazila"] as const) ensureLevelSource(map, level, TEMPLATE);
    showLevel(map, "upazila");
    const shown = [...fake.layers.values()].filter((l) => l.layout!.visibility === "visible");
    expect(shown.filter((l) => l.type === "fill").every((l) => l.source === levelSource("upazila"))).toBe(true);
    expect(shown.map((l) => l.id)).toContain(levelFillLayer("upazila"));
    expect(shown.filter((l) => l.type === "line" && l.source === levelSource("district"))).toHaveLength(1);
    expect(shown.some((l) => l.source === levelSource("division"))).toBe(false);
  });
});
