import { act, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, it, vi } from "vitest";

const setOption = vi.hoisted(() => vi.fn());
vi.mock("echarts", () => ({ init: () => ({ setOption, resize: vi.fn(), dispose: vi.fn() }) }));

import { clearHeld } from "@/features/map/hooks/useRevalidated";
import { ProfilePanel } from "@/features/map/profile/ProfilePanel";
import { useValueText } from "@/features/map/profile/SourcedValue";
import type { AdminUnit } from "@/lib/api/schemas";
import { LocaleProvider } from "@/lib/i18n/LocaleContext";

const meta = { request_id: "r", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };
const unit = (over: Partial<AdminUnit> = {}): AdminUnit => ({
  code: "BD2003",
  name_en: "Bandarban",
  name_bn: "বান্দরবান",
  name_bn_available: true,
  level: "district",
  parent: { code: "BD20", name_en: "Chattogram", level: "division" },
  boundary_version: "v1",
  has_geometry: true,
  children_count: 1,
  is_demo: false,
  entity_id: 1,
  bbox: [92, 21, 93, 22],
  centroid: [92.3, 21.8],
  codes: [],
  aliases: [],
  ...over,
});
const UPAZILA = unit({
  code: "BD200304",
  name_en: "Ali Kadam",
  name_bn: null,
  name_bn_available: false,
  level: "upazila",
  parent: { code: "BD2003", name_en: "Bandarban", level: "district" },
  children_count: 0,
});

const item = (id: string, label: string, value: number | string | null, over: object = {}) => ({
  id,
  label_en: label,
  label_bn: `${label} bn`,
  value,
  unit: "t/ha",
  period: "2023-24",
  data_nature: "observed",
  dataset_slug: "rice",
  note: null,
  note_bn: null,
  null_reason: null,
  ...over,
});
const section = (items: object[] = [], over: object = {}) => ({ items, series: [], null_reason: null, ...over });
const wc = { unit: "%", period: "2021", data_nature: "estimated", dataset_slug: "worldcover", note: "Share of cells." };
const LANDSCAPE = section([
  item("landscape_type", "Landscape type", "tree_cover", {
    ...wc,
    unit: "category",
    note: "Descriptive classification from WorldCover 2021, not an official agro-ecological zone.",
  }),
  item("lc_10", "Tree cover", 92.3, wc),
  item("lc_40", "Cropland", 7.7, wc),
  item("elevation_mean_m", "Mean height", 193.2, {
    unit: "m",
    period: "2011-2015",
    data_nature: "estimated",
    dataset_slug: "dem",
    note: "Approximate height above mean sea level (EGM2008).",
  }),
]);
const DISTRICT_SECTIONS = {
  crops: section([item("boro_yield", "Boro rice yield", 3.945)], {
    series: [
      {
        id: "boro_yield",
        label_en: "Boro rice yield",
        label_bn: "বোরো",
        unit: "t/ha",
        data_nature: "observed",
        dataset_slug: "rice",
        points: [
          { period: "2021-22", value: 3.1 },
          { period: "2022-23", value: null },
          { period: "2023-24", value: 3.945 },
        ],
      },
    ],
  }),
  climate: section([
    item("rain_annual", "Rainfall in the year", 3653.9, { unit: "mm", period: "2025", dataset_slug: "nasa", note: "Sum of months." }),
    item("temp_mean", "Mean temperature", 24.2, { unit: "°C", period: "2025", dataset_slug: "nasa", note: "Mean of months." }),
  ]),
  drought_heat: section(),
  flood: section(),
  soil: section([
    item("suitability_boro", "Suitability for Boro", "incomplete_data", { unit: "class", period: "static", dataset_slug: "soil" }),
    item("salinity", "Soil salinity", null, {
      unit: "dS/m",
      period: null,
      data_nature: null,
      dataset_slug: null,
      null_reason: "Needs an SRDI data agreement.",
    }),
  ]),
  prices: section([item("rice_price", "Coarse rice retail price", 47, { unit: "BDT/kg", period: "2024-11", dataset_slug: "wfp" })]),
  alerts: {
    items: [
      {
        alert_id: "a",
        category: "heat_stress",
        severity: "warning",
        admin_code: "BD2003",
        admin_name_en: "Bandarban",
        admin_name_bn: null,
        period_label: "2025",
        metric_label: "Months above 35 °C",
        observed_value: 3,
        threshold_value: 2,
        unit: "months",
        data_nature: "estimated",
        dataset_slug: "nasa",
        summary: "Three hot months.",
      },
    ],
    null_reason: null,
  },
  simulations: {
    runs: [
      {
        run_id: 11,
        scenario_slug: "s",
        scenario_name: "Dry season check",
        crop_code: "rice_boro",
        target_period: "2026-27",
        finished_at: "2027-01-01T00:00:00Z",
      },
    ],
    null_reason: null,
  },
};
const NONE = "No verified upazila figures are held.";
const EMPTY_SECTIONS = {
  ...Object.fromEntries(
    ["crops", "climate", "drought_heat", "flood", "soil", "prices"].map((k) => [k, section([], { null_reason: NONE })]),
  ),
  alerts: { items: [], null_reason: "Alerts are worked out by district." },
  simulations: { runs: [], null_reason: "Scenarios run by district, not by upazila." },
};
const source = (slug: string) => ({
  dataset_slug: slug,
  title: `Title of ${slug}`,
  citation: `Citation of ${slug}`,
  license_name: "CC BY 4.0",
  source_url: "https://example.org/",
  data_nature: "observed",
  is_demo: false,
});
const profileOf = (u: AdminUnit) => ({
  boundary_version: "v1",
  identity: {
    ...u,
    area: item("area_km2", "Area", 4591, { unit: "km2", period: "static", data_nature: "reference", dataset_slug: "cod" }),
  },
  hierarchy: [{ level: "division", code: "BD20", name_en: "Chattogram", name_bn: null }],
  landscape: LANDSCAPE,
  ...(u.level === "district" ? DISTRICT_SECTIONS : EMPTY_SECTIONS),
  parent_district:
    u.level === "district" ? null : { code: "BD2003", name_en: "Bandarban", name_bn: null, sections: DISTRICT_SECTIONS },
  sources: ["rice", "worldcover", "dem", "nasa", "wfp", "cod"].map(source),
});

const urls: URL[] = [];
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const onClose = vi.fn();
const onSelect = vi.fn();

const show = (u: AdminUnit = unit(), children: AdminUnit[] = [UPAZILA]) =>
  render(
    <LocaleProvider>
      <ProfilePanel parentNameBn="চট্টগ্রাম" unit={u} childUnits={children} metadata={null} boundaryVersion="v9" onClose={onClose} onSelect={onSelect} />
    </LocaleProvider>,
  );
const open = async (name: string) => {
  await screen.findByText("Title of cod");
  await userEvent.setup().click(screen.getByRole("tab", { name }));
  return screen.getByRole("tabpanel");
};

describe("class names", () => {
  // SuitabilityClass and LandscapeType in the API.
  it.each(["high", "moderate", "marginal", "unsuitable", "incomplete_data", "tree_cover", "cropland", "mixed", "mangrove_coastal", "built_up", "water_wetland"])(
    "has words for %s",
    (value) => {
      const { result } = renderHook(() => useValueText());
      expect(result.current(value)).not.toBe(value);
    },
  );
});

describe("unit profile panel", () => {
  beforeEach(() => {
    window.localStorage.clear();
    urls.length = 0;
    onClose.mockReset();
    onSelect.mockReset();
    setOption.mockReset();
    clearHeld();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = new URL(String(input), "http://x");
        urls.push(url);
        return json({ data: profileOf(url.pathname.includes("BD200304") ? UPAZILA : unit()), meta });
      }),
    );
  });

  it("asks for the profile in the boundary version shown on the map", async () => {
    show();
    await screen.findByText("Title of cod");
    expect(urls.map((u) => u.pathname + u.search)).toEqual([
      "/api/v1/admin-units/BD2003/profile?boundary_version=v9",
    ]);
  });

  it("has seven tabs that work from the keyboard", async () => {
    const user = userEvent.setup();
    show();
    const tabs = await screen.findAllByRole("tab");
    const names = ["Overview", "Landscape", "Crops", "Climate & water", "Markets", "Simulations", "Sources"];
    expect(tabs).toEqual(names.map((name) => screen.getByRole("tab", { name })));
    act(() => tabs[0]!.focus());
    await user.keyboard("{ArrowRight}{Enter}");
    expect(screen.getByRole("tab", { name: "Landscape" })).toHaveAttribute("aria-selected", "true");
    const panel = screen.getByRole("tabpanel");
    expect(panel).toHaveAccessibleName("Landscape");
    await user.keyboard("{End}{Enter}");
    expect(screen.getByRole("tab", { name: "Sources" })).toHaveAttribute("aria-selected", "true");
  });

  it("shows unit, period, nature and source with a value", async () => {
    show();
    const row = within(await open("Crops")).getByTestId("values-rice-2023-24");
    for (const text of ["Boro rice yield", "3.95 t/ha", "2023-24", "Observed", "Title of rice"]) {
      expect(row).toHaveTextContent(text);
    }
    expect(within(row).getByRole("link", { name: /Title of rice/ })).toHaveAttribute("href", "/datasets/rice");
  });

  it("words every class of the API", async () => {
    show();
    const panel = await open("Climate & water");
    expect(panel).toHaveTextContent("Not enough data to classify");
    expect(panel).not.toHaveTextContent("incomplete_data");
  });

  it("gives the reason for a missing value", async () => {
    show();
    const panel = await open("Climate & water");
    expect(panel).toHaveTextContent(/Soil salinity.*No verified data.*Needs an SRDI data agreement\./);
  });

  it("names a shared source once, and keeps each value's own note", async () => {
    show();
    const group = within(await open("Climate & water")).getByTestId("values-nasa-2025");
    expect(within(group).getAllByRole("link", { name: "Title of nasa" })).toHaveLength(1);
    expect(group).toHaveTextContent(/Rainfall in the year.*Sum of months\..*Mean temperature.*Mean of months\./);
  });

  it("uses the Bangla name of the area above, and Bangla digits", async () => {
    window.localStorage.setItem("bdtwin_locale", "bn");
    show();
    expect(await screen.findByRole("button", { name: "চট্টগ্রাম" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "উপজেলা (১)" })).toBeInTheDocument();
  });

  it("keeps district values of an upazila in a block of their own", async () => {
    show(UPAZILA, []);
    const panel = await open("Crops");
    const block = within(panel).getByRole("region", { name: "District-level value (Bandarban)" });
    expect(block).toHaveTextContent("3.95 t/ha");
    expect(panel).toHaveTextContent(NONE);
    block.remove();
    expect(panel).not.toHaveTextContent("3.95");
  });

  it("names the landscape with its disclaimer, and heights with their datum", async () => {
    show();
    const panel = await open("Landscape");
    expect(panel).toHaveTextContent("Mostly tree cover");
    expect(panel).toHaveTextContent("not an official agro-ecological zone");
    expect(panel).toHaveTextContent("EGM2008");
    const table = await within(panel).findByRole("table", { name: /Land cover/ });
    expect(within(table).getByRole("row", { name: /Cropland 7\.7/ })).toBeInTheDocument();
  });

  it("leaves a gap in the crop trend where the source has none, also in the table", async () => {
    show();
    const panel = await open("Crops");
    await waitFor(() => expect(setOption).toHaveBeenCalled());
    const { series } = setOption.mock.calls.at(-1)![0] as { series: { data: unknown[]; connectNulls?: boolean }[] };
    expect(series[0]!.data).toEqual([3.1, null, 3.945]);
    expect(series[0]!.connectNulls).toBe(false);
    await userEvent.setup().click(within(panel).getByText("Show as a table"));
    expect(within(panel).getByRole("row", { name: /2022-23.*No verified data/ })).toBeInTheDocument();
  });

  it("lists alerts, simulations, upazilas and existing links", async () => {
    show();
    await screen.findByText("Title of cod");
    expect(screen.getByRole("tabpanel")).toHaveTextContent(/Three hot months/);
    expect(screen.getByRole("link", { name: /Open Crop/ })).toHaveAttribute("href", "/crops?unit=BD2003");
    expect(screen.getByRole("link", { name: /Export PDF/ })).toHaveAttribute("href", `/reports/district/BD2003?bv=${unit().boundary_version}`);
    expect(screen.getByRole("link", { name: ".md" })).toHaveAttribute(
      "href",
      `/api/v1/reports/district/BD2003/markdown?boundary_version=${unit().boundary_version}`,
    );
    await userEvent.setup().click(screen.getByRole("button", { name: /Ali Kadam/ }));
    expect(onSelect).toHaveBeenCalledWith("BD200304");
    expect(await open("Simulations")).toHaveTextContent("Dry season check");
    expect(screen.getByRole("link", { name: /Dry season check/ })).toHaveAttribute("href", "/scenarios?run=11");
  });

  it("shows the English name when there is no verified Bangla name", async () => {
    window.localStorage.setItem("bdtwin_locale", "bn");
    show(UPAZILA, []);
    expect(await screen.findByRole("heading", { level: 2 })).toHaveTextContent("Ali Kadam");
    expect(screen.getByTestId("unavailable-translation")).toBeInTheDocument();
  });

  it("marks synthetic units", async () => {
    show(unit({ is_demo: true }));
    expect(screen.getByText(/Demo · synthetic/)).toBeInTheDocument();
    await screen.findByText("Title of cod");
  });

  it("moves focus in, and back when it closes", async () => {
    const before = document.createElement("button");
    document.body.append(before);
    before.focus();
    const { unmount } = show();
    const close = screen.getByRole("button", { name: "Close" });
    expect(close).toHaveFocus();
    await userEvent.setup().click(close);
    expect(onClose).toHaveBeenCalled();
    unmount();
    expect(before).toHaveFocus();
    before.remove();
  });

  it("keeps the identity readable when the profile fails", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({}, 503)));
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent("503");
    expect(screen.getByTestId("district-drawer")).toHaveTextContent("BD2003");
  });

  it("does not ask for figures of a division", async () => {
    show(unit({ code: "BD20", name_en: "Chattogram", level: "division", parent: null }), [unit()]);
    expect(screen.getByTestId("district-drawer")).toHaveTextContent("No figures are held for divisions");
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
    expect(urls).toHaveLength(0);
  });

  it("has no accessibility violations on any tab", async () => {
    const { container } = show();
    await screen.findByText("Title of cod");
    for (const tab of screen.getAllByRole("tab")) {
      await userEvent.setup().click(tab);
      const { violations } = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
      expect(violations.map((v) => `${tab.textContent}: ${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
    }
  });
});
