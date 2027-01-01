import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { clearHeld } from "@/features/map/hooks/useRevalidated";
import { ComparePanel } from "@/features/map/profile/ComparePanel";
import { togglePin } from "@/features/map/map-state";
import { LocaleProvider } from "@/lib/i18n/LocaleContext";

const meta = { request_id: "r", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };
const item = (id: string, label: string, value: number | null, over: object = {}) => ({
  id,
  label_en: label,
  label_bn: label,
  value,
  unit: "t/ha",
  period: "2023-24",
  data_nature: "observed",
  dataset_slug: "rice",
  note: null,
  note_bn: null,
  null_reason: value === null ? "why" : null,
  ...over,
});
const section = (items: object[] = [], null_reason: string | null = null) => ({ items, series: [], null_reason });
const profile = (code: string, name: string, level: string, crops: object[], prices: object[]) => ({
  boundary_version: "v1",
  identity: {
    code,
    name_en: name,
    name_bn: null,
    name_bn_available: false,
    level,
    parent: null,
    boundary_version: "v1",
    has_geometry: true,
    children_count: 0,
    is_demo: false,
    entity_id: 1,
    bbox: null,
    centroid: null,
    codes: [],
    aliases: [],
    area: item("area_km2", "Area", 10, { unit: "km2", period: "static", dataset_slug: "cod" }),
  },
  hierarchy: [],
  landscape: section([item("lc_40", "Cropland", 40, { unit: "%", period: "2021", dataset_slug: "wc" })]),
  crops: section(crops),
  climate: section(),
  drought_heat: section(),
  flood: section(),
  soil: section(),
  prices: section(prices),
  alerts: { items: [], null_reason: null },
  simulations: { runs: [], null_reason: null },
  parent_district: null,
  sources: ["rice", "wc", "cod", "wfp"].map((slug) => ({
    dataset_slug: slug,
    title: `Title of ${slug}`,
    citation: null,
    license_name: null,
    source_url: null,
    data_nature: "observed",
    is_demo: false,
  })),
});
const price = (value: number, period: string) =>
  item("rice_price", "Rice price", value, { unit: "BDT/kg", period, dataset_slug: "wfp" });
const peak = (value: number, period: string) =>
  item("flood_peak", "Largest flooded cropland on record", value, { unit: "ha", period, dataset_slug: "eve" });
const PROFILES: Record<string, object> = {
  D1: profile("D1", "Alpha", "district", [item("boro_yield", "Boro rice yield", 4)], [price(50, "2026-10")]),
  D2: profile("D2", "Beta", "district", [item("boro_yield", "Boro rice yield", 3)], [price(47, "2024-11")]),
  U1: profile("U1", "Gamma", "upazila", [], []),
};
const onRemove = vi.fn();
const show = (codes: string[]) =>
  render(
    <LocaleProvider>
      <ComparePanel codes={codes} boundaryVersion="v1" onRemove={onRemove} />
    </LocaleProvider>,
  );

describe("comparison", () => {
  beforeEach(() => {
    clearHeld();
    Object.assign(PROFILES.D1!, { flood: section([peak(9000, "2024-07-D2")]) });
    Object.assign(PROFILES.D2!, { flood: section([peak(40000, "2020-07-D3")]) });
    onRemove.mockReset();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const code = /admin-units\/(\w+)\//.exec(String(input))![1]!;
        const data = PROFILES[code];
        return new Response(JSON.stringify(data ? { data, meta } : {}), {
          status: data ? 200 : 404,
          headers: { "content-type": "application/json" },
        });
      }),
    );
  });

  it("gives unit, period and source once per row, with one column per area", async () => {
    show(["D1", "D2"]);
    const row = await screen.findByRole("row", { name: /Boro rice yield/ });
    await waitFor(() => expect(row).toHaveTextContent("3"));
    expect(within(row).getByRole("rowheader")).toHaveTextContent("t/ha · 2023-24");
    expect(row.textContent?.match(/t\/ha/g)).toHaveLength(1);
    expect(row.textContent?.match(/2023-24/g)).toHaveLength(1);
    expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(["4", "3", "Title of rice"]);
    expect(screen.getByRole("columnheader", { name: /Alpha/ })).toBeInTheDocument();
  });

  it("never sets values of different periods side by side", async () => {
    show(["D1", "D2"]);
    const row = await screen.findByRole("row", { name: /Rice price/ });
    await waitFor(() => expect(row).toHaveTextContent("Latest figure is for Nov 2024"));
    expect(within(row).getByRole("rowheader")).toHaveTextContent("Oct 2026");
    expect(row).not.toHaveTextContent("47");
  });

  it("shows every record with its own date", async () => {
    show(["D1", "D2"]);
    const row = await screen.findByRole("row", { name: /Largest flooded/ });
    await waitFor(() => expect(row).toHaveTextContent("40,000"));
    expect(row).toHaveTextContent("9,000");
    expect(row).toHaveTextContent("2024");
    expect(row).toHaveTextContent("2020");
    expect(row).not.toHaveTextContent("Latest figure is for");
    expect(within(row).getByRole("rowheader")).not.toHaveTextContent(/20\d\d/);
  });

  it("shows district-only rows as having no verified data for an upazila", async () => {
    show(["D1", "U1"]);
    const row = await screen.findByRole("row", { name: /Boro rice yield/ });
    await waitFor(() => expect(screen.getByRole("columnheader", { name: /Gamma/ })).toBeInTheDocument());
    expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(["4", "No verified data", "Title of rice"]);
  });

  it("marks a synthetic area", async () => {
    const real = PROFILES.D2 as { identity: object };
    PROFILES.D9 = { ...real, identity: { ...real.identity, code: "D9", name_en: "Made up", is_demo: true } };
    show(["D1", "D9"]);
    const head = await screen.findByRole("columnheader", { name: /Made up/ });
    expect(head).toHaveTextContent(/Demo · synthetic/);
    expect(screen.getByRole("columnheader", { name: /Alpha/ })).not.toHaveTextContent(/Demo/);
  });

  it("warns when kept figures could not be checked", async () => {
    show(["D1", "D2"]).unmount();
    const first = show(["D1", "D2"]);
    await screen.findByRole("row", { name: /Boro rice yield/ });
    first.unmount();
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 503 })));
    show(["D1", "D2"]);
    expect(screen.getByRole("row", { name: /Boro rice yield/ })).toBeInTheDocument();
    expect((await screen.findAllByText(/Could not check for newer values/)).length).toBeGreaterThan(0);
  });

  it("says which area could not be loaded, and lets it be removed", async () => {
    show(["D1", "XX"]);
    const head = await screen.findByRole("columnheader", { name: /XX.*could not be loaded/ });
    await userEvent.setup().click(within(head).getByRole("button", { name: "Remove XX" }));
    expect(onRemove).toHaveBeenCalledWith("XX");
  });

  it("asks for a second area when there is only one", async () => {
    show(["D1"]);
    expect(await screen.findByText(/Choose another area/)).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = show(["D1", "D2", "U1"]);
    await screen.findByRole("columnheader", { name: /Gamma/ });
    const { violations } = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(violations.map((v) => v.id)).toEqual([]);
  });
});

describe("togglePin", () => {
  it("adds, removes, and refuses a fourth", () => {
    expect(togglePin(["A"], "B")).toEqual(["A", "B"]);
    expect(togglePin(["A", "B"], "A")).toEqual(["B"]);
    expect(togglePin(["A", "B", "C"], "D")).toBeNull();
    expect(togglePin(["A", "B", "C"], "C")).toEqual(["A", "B"]);
  });
});
