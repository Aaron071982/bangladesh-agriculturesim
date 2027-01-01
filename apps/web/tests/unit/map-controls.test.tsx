import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { clearHeld } from "@/features/map/hooks/useRevalidated";
import { NationalMap } from "@/features/map/NationalMap";
import type { MapEngineProps } from "@/features/map/types";
import { LocaleProvider } from "@/lib/i18n/LocaleContext";
import { MAP_MESSAGES } from "@/lib/i18n/mapMessages";

const replace = vi.fn();
const search = { current: new URLSearchParams() };
vi.mock("next/navigation", () => ({
  usePathname: () => "/map",
  useRouter: () => ({ replace, push: vi.fn(), back: vi.fn() }),
  useSearchParams: () => search.current,
}));
const engine: { props: MapEngineProps } = { props: {} as MapEngineProps };
vi.mock("@/features/map/MapViewport", () => ({
  MapViewport: (props: MapEngineProps) => {
    engine.props = props;
    return <div data-testid="map" />;
  },
}));

const meta = { request_id: "r", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };
const metric = (id: string, label: string, over: object = {}) => ({
  id,
  label_en: label,
  label_bn: `${label} (bn)`,
  unit: "t/ha",
  diverging: false,
  levels: ["district"],
  group: "crops",
  data_nature: "observed",
  dataset_slug: "rice",
  citation: "Source of rice",
  note_en: "A note.",
  note_bn: "টীকা।",
  available_periods: ["2023-24", "2022-23"],
  ...over,
});
const METRICS = [
  metric("boro_yield", "Boro rice yield"),
  metric("cropland_share", "Cropland", {
    unit: "%",
    levels: ["district", "upazila"],
    group: "landscape",
    available_periods: ["2021"],
  }),
];
const unit = (code: string, name: string, level: string, parent: object | null) => ({
  code,
  name_en: name,
  name_bn: level === "district" ? `${name} বাংলা` : null,
  name_bn_available: level === "district",
  level,
  parent,
  boundary_version: "v1",
  has_geometry: true,
  children_count: 0,
  is_demo: false,
  entity_id: 1,
  bbox: [89, 23, 90, 24],
  centroid: [89.5, 23.5],
  codes: [],
  aliases: [],
});
const DIVISION = { code: "D", name_en: "Div D", level: "division" };
const UNITS = [
  unit("D1", "Alpha", "district", DIVISION),
  unit("D2", "Beta", "district", DIVISION),
  unit("U1", "Alpha Sadar", "upazila", { code: "D1", name_en: "Alpha", level: "district" }),
  unit("D", "Div D", "division", null),
];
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
  attribution: "OCHA",
  planned_source: null,
  access_classification: "open",
  dataset_slug: "cod",
  is_demo: false,
  publication: {
    version: "v1",
    audience: "internal",
    status: "active",
    boundary_version: "v1",
    tile_template: "/spatial/tiles/admin-boundaries/v1/{z}/{x}/{y}",
  },
  min_zoom: 0,
  max_zoom: 14,
  supports_3d: false,
  sort_order: 1,
  temporal_type: "static",
  reference_date: null,
  observation_start: null,
  observation_end: null,
  update_frequency: null,
  available_timestamps: null,
};

const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json", etag: '"e"' } });
const requests: URL[] = [];

function answer(input: RequestInfo | URL): Response {
  const url = new URL(String(input), "http://x");
  requests.push(url);
  const path = url.pathname.replace("/api/v1", "");
  const bv = url.searchParams.get("boundary_version") ?? "v1";
  if (path === "/spatial/layers") return json({ data: [layer], meta });
  if (path === "/map/metrics") return json({ data: { boundary_version: bv, metrics: METRICS }, meta });
  if (path.startsWith("/map/metrics/")) {
    const m = METRICS.find((x) => path.endsWith(x.id))!;
    const level = url.searchParams.get("level")!;
    const held = m.levels.includes(level);
    const values = level === "upazila" ? { U1: held ? 50 : null } : { D1: 4.25, D2: null };
    return json({
      data: {
        metric_id: m.id,
        boundary_version: bv,
        level,
        period: held ? (url.searchParams.get("period") ?? m.available_periods[0]) : null,
        available_periods: m.available_periods,
        unit: m.unit,
        data_nature: m.data_nature,
        dataset_slug: m.dataset_slug,
        citation: m.citation,
        is_demo: false,
        values,
        null_reasons: Object.fromEntries(
          Object.entries(values).flatMap(([k, v]) => (v === null ? [[k, `No figure for ${k}.`]] : [])),
        ),
      },
      meta,
    });
  }
  if (path === "/admin-units") {
    return json({ data: UNITS.filter((u) => u.level === "district"), meta: { ...meta, total: 2, limit: 500, offset: 0 } });
  }
  const found = UNITS.find((u) => path === `/admin-units/${u.code}`);
  if (found) return json({ data: found, meta });
  return json({ error: { code: "not_found", message: path, details: [], request_id: null } }, 404);
}

const show = (query = "") => {
  search.current = new URLSearchParams(query);
  window.history.replaceState(null, "", `/map?${query}`);
  return render(
    <LocaleProvider>
      <NationalMap />
    </LocaleProvider>,
  );
};
const painted = () => waitFor(() => expect(engine.props.thematic).toBeTruthy());
const lastUrl = () => new URL(String(replace.mock.calls.at(-1)?.[0]), "http://x").searchParams;
const pick = async (label: string | RegExp, option: string | RegExp) => {
  const user = userEvent.setup();
  await user.click(await screen.findByRole("combobox", { name: label }));
  await user.click(await screen.findByRole("option", { name: option }));
};

describe("map colouring controls", () => {
  beforeEach(() => {
    window.localStorage.clear();
    replace.mockReset();
    requests.length = 0;
    clearHeld();
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => answer(input)));
  });

  it("opens on Boro yield by district with a legend that lists units without data", async () => {
    show();
    await painted();
    expect(engine.props.level).toBe("district");
    expect(engine.props.thematic).toMatchObject({ noDataCodes: ["D2"], uncertainCodes: [] });
    expect(engine.props.thematic!.colorByCode.D1).toMatch(/^#/);
    const legend = screen.getByTestId("map-legend");
    expect(legend).toHaveTextContent("Boro rice yield");
    expect(legend).toHaveTextContent("t/ha");
    expect(legend).toHaveTextContent("2023-24");
    expect(legend).toHaveTextContent("No verified data (1)");
    expect(legend).toHaveTextContent("Source of rice");
  });

  it("lists 'No verified data' even when every unit has a value", async () => {
    show("metric=cropland_share&level=upazila");
    await painted();
    expect(screen.getByTestId("map-legend")).toHaveTextContent("No verified data (0)");
  });

  it("leaves the overview map uncoloured", async () => {
    render(<NationalMap variant="overview" />);
    await waitFor(() => expect(engine.props.layers.length).toBe(1));
    expect(engine.props.level).toBeUndefined();
    expect(engine.props.thematic ?? null).toBeNull();
    expect(screen.queryByTestId("map-legend")).not.toBeInTheDocument();
    expect(requests.some((u) => u.pathname.includes("/map/metrics"))).toBe(false);
  });

  it("changes metric, and records it in the address", async () => {
    show();
    await painted();
    await pick("Colour by", "Cropland");
    await waitFor(() => expect(engine.props.thematic?.key).toContain("cropland_share"));
    expect(lastUrl().get("metric")).toBe("cropland_share");
    expect(screen.getByTestId("map-legend")).toHaveTextContent("Cropland");
  });

  it("changes period", async () => {
    show();
    await painted();
    await pick("Period", "2022-23");
    await waitFor(() => expect(engine.props.thematic?.key).toContain("2022-23"));
    expect(lastUrl().get("period")).toBe("2022-23");
  });

  it("restores tiles and values of the boundary version in a shared link", async () => {
    show("bv=old-v0");
    await painted();
    expect(engine.props.layers[0]!.sourcePath).toBe("/spatial/tiles/admin-boundaries/old-v0/{z}/{x}/{y}");
    const asked = requests.filter((u) => u.pathname.includes("/map/metrics"));
    expect(asked.length).toBeGreaterThan(0);
    for (const u of asked) expect(u.searchParams.get("boundary_version")).toBe("old-v0");
    expect(engine.props.thematic!.key).toContain("old-v0");
  });

  it("says so when the link names an unknown metric or period", async () => {
    const { unmount } = show("metric=rainbow");
    await painted();
    expect(screen.getByTestId("map-colour-notice")).toHaveTextContent(/rainbow.*Boro rice yield/);
    unmount();
    show("metric=boro_yield&period=1899-00");
    await painted();
    expect(screen.getByTestId("map-colour-notice")).toHaveTextContent(/1899-00.*2023-24/);
  });

  it("offers districts when a district-only metric is shown by upazila", async () => {
    const user = userEvent.setup();
    show("level=upazila");
    await painted();
    expect(engine.props.level).toBe("upazila");
    expect(engine.props.thematic).toMatchObject({ colorByCode: {}, noDataCodes: ["U1"] });
    expect(screen.getByTestId("map-legend")).toHaveTextContent("No verified data (1)");
    await user.click(screen.getByRole("button", { name: "Show districts" }));
    await waitFor(() => expect(engine.props.level).toBe("district"));
  });

  it("follows the zoom until a level is chosen, and again after a reset", async () => {
    const user = userEvent.setup();
    show("metric=cropland_share");
    await painted();
    const zoomTo = (zoom: number) =>
      act(() => engine.props.onViewStateChange!({ center: [90, 24], zoom, bearing: 0, pitch: 0 }));
    zoomTo(10);
    expect(engine.props.level).toBe("upazila");
    await user.click(screen.getByRole("radio", { name: "District" }));
    expect(engine.props.level).toBe("district");
    zoomTo(11);
    expect(engine.props.level).toBe("district");
    await user.click(screen.getByTestId("reset-map"));
    zoomTo(10);
    expect(engine.props.level).toBe("district"); // Boro yield again, held by district only
  });

  it("takes up the settings of a link followed from the map, but not its own late addresses", async () => {
    const view = show("metric=cropland_share&pin=D1,D2");
    await painted();
    const arrive = (query: string) => {
      search.current = new URLSearchParams(query);
      view.rerender(
        <LocaleProvider>
          <NationalMap />
        </LocaleProvider>,
      );
    };
    const selector = () => screen.getByRole("combobox", { name: "Colour by" });
    // Two quick changes: the address of the first arrives after the second was made.
    await pick("Colour by", "Boro rice yield");
    const first = lastUrl().toString();
    await pick("Colour by", "Cropland");
    const second = lastUrl().toString();
    arrive(first);
    expect(selector()).toHaveTextContent("Cropland");
    arrive(second);
    expect(selector()).toHaveTextContent("Cropland");
    // The side navigation links to the plain map.
    arrive("");
    await waitFor(() => expect(selector()).toHaveTextContent("Boro rice yield"));
    expect(screen.queryByRole("region", { name: "Comparison" })).not.toBeInTheDocument();
  });

  it("says so when a link names a metric or period that cannot exist", async () => {
    const view = show("metric=Old%20Metric!");
    await painted();
    expect(await screen.findByText(/“Old Metric!” is not a metric on this map/)).toBeInTheDocument();
    view.unmount();
    show("metric=boro_yield&period=2023%2F24");
    expect(await screen.findByText(/no data for “2023\/24”/)).toBeInTheDocument();
  });

  it("writes the address once for a view, however often the map reports it", async () => {
    show("unit=D1");
    await painted();
    await new Promise((resolve) => setTimeout(resolve, 450)); // let earlier writes pass
    const report = async (zoom: number) => {
      act(() => engine.props.onViewStateChange!({ center: [90, 24], zoom, bearing: 0, pitch: 0 }));
      await act(() => new Promise((resolve) => setTimeout(resolve, 450)));
    };
    replace.mockClear();
    await report(8);
    expect(replace).toHaveBeenCalledTimes(1);
    await report(8); // drawing and resizing report a view that did not change
    expect(replace).toHaveBeenCalledTimes(1);
    await report(9);
    expect(replace).toHaveBeenCalledTimes(2);
  });

  it("does not write the camera over a link that is being followed", async () => {
    show("unit=D1");
    await painted();
    await new Promise((resolve) => setTimeout(resolve, 450));
    const link = document.createElement("a");
    link.href = "/reports/district/D1";
    link.addEventListener("click", (e) => e.preventDefault()); // as the router does
    document.body.append(link);
    const move = (zoom: number) =>
      act(() => engine.props.onViewStateChange!({ center: [90, 24], zoom, bearing: 0, pitch: 0 }));
    const wait = () => act(() => new Promise((resolve) => setTimeout(resolve, 450)));
    replace.mockClear();
    move(8); // still waiting to be written
    link.click();
    move(8.5); // the map is still gliding
    await wait();
    expect(replace).not.toHaveBeenCalled();
    document.body.dispatchEvent(new Event("pointerdown", { bubbles: true })); // stayed after all
    move(9);
    await wait();
    expect(replace).toHaveBeenCalledTimes(1);
    link.remove();
  });

  describe("selecting areas", () => {
    /** Answers for single units wait until they are released by code. */
    const slowUnits = () => {
      const waiting = new Map<string, () => void>();
      vi.stubGlobal(
        "fetch",
        vi.fn((input: RequestInfo | URL) => {
          const code = /\/admin-units\/(\w+)(\?|$)/.exec(String(input))?.[1];
          if (!code) return Promise.resolve(answer(input));
          return new Promise<Response>((resolve) => waiting.set(code, () => resolve(answer(input))));
        }),
      );
      return async (code: string) => {
        await waitFor(() => expect(waiting.has(code)).toBe(true));
        await act(async () => waiting.get(code)!());
      };
    };
    const choose = (code: string) =>
      act(() => engine.props.onFeatureSelect!({ code, name: code, level: "district" }));

    it("keeps the newest choice when an older one answers last", async () => {
      const release = slowUnits();
      show();
      await painted();
      choose("D1");
      choose("D2");
      await release("D2");
      expect(await screen.findByTestId("district-drawer")).toHaveTextContent("Beta");
      await release("D1");
      expect(screen.getByTestId("district-drawer")).toHaveTextContent("Beta");
      expect(lastUrl().get("unit")).toBe("D2");
    });

    it("stays closed when the map was reset before the answer came", async () => {
      const release = slowUnits();
      show();
      await painted();
      choose("D1");
      await userEvent.setup().click(screen.getByTestId("reset-map"));
      await release("D1");
      expect(screen.queryByTestId("district-drawer")).not.toBeInTheDocument();
    });

    it("loads the same district again for other boundaries", async () => {
      vi.stubGlobal(
        "fetch",
        vi.fn(async (input: RequestInfo | URL) =>
          /admin-units\/D1\?boundary_version=old-v0/.test(String(input))
            ? json({ data: { ...UNITS[0], name_en: "Alpha of old", boundary_version: "old-v0" }, meta })
            : answer(input),
        ),
      );
      const view = show("unit=D1");
      expect(await screen.findByTestId("district-drawer")).toHaveTextContent("Alpha");
      search.current = new URLSearchParams("unit=D1&bv=old-v0");
      view.rerender(
        <LocaleProvider>
          <NationalMap />
        </LocaleProvider>,
      );
      await waitFor(() => expect(screen.getByTestId("district-drawer")).toHaveTextContent("Alpha of old"));
      expect(screen.getByRole("link", { name: /Export PDF/ })).toHaveAttribute(
        "href",
        "/reports/district/D1?bv=old-v0",
      );
    });
  });

  it("marks a map of synthetic boundaries, though the published ones are real", async () => {
    const view = show();
    await painted();
    expect(within(screen.getByTestId("map-legend")).queryByText(/Demo · synthetic/)).not.toBeInTheDocument();
    view.unmount();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const res = answer(input);
        if (!String(input).includes("/admin-units?")) return res;
        const body = (await res.json()) as { data: object[] };
        return json({ ...body, data: body.data.map((u) => ({ ...u, is_demo: true })) });
      }),
    );
    show("bv=demo-v0");
    await waitFor(() => expect(screen.getByTestId("map-legend")).toHaveTextContent(/Demo · synthetic/));
    expect(engine.props.layers.find((l) => l.id === "admin-boundaries")).toMatchObject({ isDemo: true });
  });

  it("does not colour divisions, and says why", async () => {
    show("level=division");
    await waitFor(() => expect(engine.props.level).toBe("division"));
    expect(await screen.findByText(/No values are held for divisions/)).toBeInTheDocument();
    expect(engine.props.thematic ?? null).toBeNull();
    const values = requests.filter((u) => u.pathname.includes("/map/metrics/"));
    expect(values.some((u) => u.searchParams.get("level") === "division")).toBe(false);
  });

  it("describes the unit under the pointer", async () => {
    show();
    await painted();
    act(() => engine.props.onFeatureHover!({ code: "D1", level: "district", name: "Alpha" }, { x: 10, y: 20 }));
    const tip = screen.getByTestId("map-tooltip");
    for (const text of ["Alpha", "D1", "4.25", "t/ha", "2023-24"]) expect(tip).toHaveTextContent(text);
    act(() => engine.props.onFeatureHover!({ code: "D2", level: "district", name: "Beta" }, { x: 10, y: 20 }));
    expect(screen.getByTestId("map-tooltip")).toHaveTextContent("No verified data");
    act(() => engine.props.onFeatureHover!(null));
    expect(screen.queryByTestId("map-tooltip")).not.toBeInTheDocument();
  });

  it("gives every value as text in the district list", async () => {
    show();
    await painted();
    expect(screen.getByRole("option", { name: /Alpha.*4\.25/ })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Beta.*No verified data/ })).toBeInTheDocument();
  });

  it("shows the way up from the selected unit", async () => {
    const user = userEvent.setup();
    show("unit=U1");
    const trail = await screen.findByRole("navigation", { name: "Selected area" });
    await waitFor(() => expect(trail).toHaveTextContent(/Bangladesh.*Div D.*Alpha.*Alpha Sadar/));
    await user.click(within(trail).getByText("Alpha"));
    await waitFor(() => expect(lastUrl().get("unit")).toBe("D1"));
  });

  it("restores compared areas from the link, and explains the limit of three", async () => {
    const user = userEvent.setup();
    show("unit=D2&pin=D1,U1,X1");
    expect(await screen.findByRole("region", { name: "Comparison" })).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Compare" }));
    expect(screen.getByText(/Up to 3 areas can be compared/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remove X1" }));
    expect(screen.queryByText(/Up to 3 areas can be compared/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(lastUrl().get("pin")).toBe("D1,U1,D2");
    await user.click(screen.getByRole("button", { name: "Stop comparing" }));
    expect(lastUrl().get("pin")).toBe("D1,U1");
  });

  it("explains that 3D is not coloured", async () => {
    show("mode=3d");
    expect(await screen.findByText(/Colours are shown on the 2D map only/)).toBeInTheDocument();
    expect(engine.props.thematic ?? null).toBeNull();
    const selector = screen.getByRole("combobox", { name: "Colour by" });
    expect(selector.hasAttribute("disabled") || selector.getAttribute("aria-disabled") === "true").toBe(true);
  });

  it("keeps the map usable when the metric list fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) =>
        String(input).includes("/map/metrics") ? json({}, 503) : answer(input),
      ),
    );
    show();
    expect(await screen.findByText(/Map colours could not be loaded/)).toBeInTheDocument();
    expect(await screen.findByRole("option", { name: /Alpha/ })).toBeInTheDocument();
  });

  it("speaks Bangla", async () => {
    window.localStorage.setItem("bdtwin_locale", "bn");
    show();
    await painted();
    const legend = screen.getByTestId("map-legend");
    expect(legend).toHaveTextContent("Boro rice yield (bn)");
    expect(legend).toHaveTextContent(MAP_MESSAGES.bn.mapNoData);
    expect(legend).toHaveTextContent("৪.২৫");
  });

  it("has every string in both languages, with the same placeholders", () => {
    const slots = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();
    expect(Object.keys(MAP_MESSAGES.bn).sort()).toEqual(Object.keys(MAP_MESSAGES.en).sort());
    for (const [key, en] of Object.entries(MAP_MESSAGES.en)) {
      const bn = MAP_MESSAGES.bn[key as keyof typeof MAP_MESSAGES.bn];
      expect(bn.trim(), key).not.toBe("");
      expect(slots(bn), key).toEqual(slots(en));
    }
  });
});
