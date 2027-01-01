import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { clearHeld } from "@/features/map/hooks/useRevalidated";
import type { MapEngineProps } from "@/features/map/types";
import { DistrictResultsMap } from "@/features/scenarios/DistrictResultsMap";
import { LocaleProvider } from "@/lib/i18n/LocaleContext";

const engine: { props: MapEngineProps } = { props: {} as MapEngineProps };
vi.mock("@/features/map/MapViewport", () => ({
  MapViewport: (props: MapEngineProps) => {
    engine.props = props;
    return <div data-testid="map" />;
  },
}));

const meta = { request_id: "r", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };
const output = (code: string, label: string, unit: string, over: object = {}) => ({
  metric_code: code,
  metric_label: label,
  unit,
  baseline_value: 100,
  scenario_value: 90,
  delta_value: -10,
  delta_pct: -10,
  delta_pct_null_reason: null,
  lower_80: 85,
  upper_80: 95,
  lower_95: 80,
  upper_95: 98,
  data_nature: "scenario",
  is_hypothetical: true,
  spans_zero: false,
  ...over,
});
const NO_INTERVAL = { lower_80: null, upper_80: null, lower_95: null, upper_95: null, spans_zero: null };
const ZERO_BASE = {
  ...NO_INTERVAL,
  baseline_value: 0,
  scenario_value: 5,
  delta_value: 5,
  delta_pct: null,
  delta_pct_null_reason: "baseline_zero",
};
const outputs = (production: object = {}) => [
  output("production_mt", "Boro rice milled production", "t", production),
  output("area_ha", "Harvested area", "ha", { ...NO_INTERVAL, scenario_value: 100, delta_value: 0, delta_pct: 0 }),
  output("fiscal_subsidy_outlay_m_bdt", "Subsidy outlay", "10^6 BDT", ZERO_BASE),
  output("national_rice_ssr_pct", "National rice SSR", "%"),
];
const district = (n: number, name: string, over: object = {}) => ({
  run_id: n,
  admin_code: `D${n}`,
  admin_name_en: name,
  admin_name_bn: null,
  status: "succeeded",
  null_reason: null,
  outputs: outputs(),
  ...over,
});
const RESULTS = {
  run_id: 4,
  scenario_id: 4,
  status: "succeeded",
  boundary_version: "v7",
  data_nature: "scenario",
  supports_causal_claims: false,
  is_demo: false,
  districts: [
    district(1, "Alpha"),
    district(2, "Beta", { outputs: outputs({ scenario_value: 97, delta_value: -3, delta_pct: -3, spans_zero: true, upper_95: 104 }) }),
    district(3, "Gamma", { status: "failed", null_reason: "No yield is held.", outputs: [] }),
  ],
};
const NOTE =
  "The current engine uses mostly uniform national coefficients (heat, subsidy, area, price), so differences between districts mainly reflect baseline production and water balance.";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const show = async () => {
  const view = render(
    <LocaleProvider>
      <DistrictResultsMap runId={4} />
    </LocaleProvider>,
  );
  await waitFor(() => expect(engine.props.thematic).toBeTruthy());
  return view;
};
const pick = async (option: string) => {
  const user = userEvent.setup();
  await user.click(screen.getByRole("combobox", { name: "Result" }));
  await user.click(await screen.findByRole("option", { name: option }));
};

describe("district results map", () => {
  beforeEach(() => {
    window.localStorage.clear();
    clearHeld();
    engine.props = {} as MapEngineProps;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) =>
        String(input).includes("/scenarios/runs/4/districts") ? json({ data: RESULTS, meta }) : json({}, 404),
      ),
    );
  });

  it("marks results of synthetic data, and only those", async () => {
    const view = await show();
    expect(screen.queryByText(/Demo · synthetic/)).not.toBeInTheDocument();
    view.unmount();
    clearHeld();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) =>
        String(input).includes("/districts") ? json({ data: { ...RESULTS, is_demo: true }, meta }) : json({}, 404),
      ),
    );
    await show();
    expect(await screen.findByText(/Demo · synthetic/)).toBeInTheDocument();
    expect(engine.props.layers[0]).toMatchObject({ isDemo: true });
  });

  it("opens on the change in production, in tonnes, in the boundaries of the run", async () => {
    await show();
    expect(engine.props.level).toBe("district");
    expect(engine.props.layers[0]!.sourcePath).toBe("/spatial/tiles/admin-boundaries/v7/{z}/{x}/{y}");
    const legend = screen.getByTestId("map-legend");
    expect(legend).toHaveTextContent("Boro rice milled production");
    expect(legend).toHaveTextContent("Change, t");
    expect(legend).toHaveTextContent("-10");
    expect(engine.props.thematic!.noDataCodes).toEqual(["D3"]);
  });

  it("hatches districts whose change cannot be told from zero", async () => {
    await show();
    expect(engine.props.thematic!.uncertainCodes).toEqual(["D2"]);
    expect(engine.props.thematic!.colorByCode.D2).toBeTruthy();
    expect(screen.getByTestId("map-legend")).toHaveTextContent("Change not distinguishable from zero (1)");
  });

  it("switches to the change in percent, where 0 is a value and a zero baseline is not", async () => {
    await show();
    await userEvent.setup().click(screen.getByRole("radio", { name: "Change in %" }));
    expect(screen.getByTestId("map-legend")).toHaveTextContent("Change, %");
    await pick("Harvested area");
    expect(Object.keys(engine.props.thematic!.colorByCode)).toEqual(["D1", "D2"]);
    await pick("Subsidy outlay");
    expect(engine.props.thematic!.noDataCodes).toEqual(["D1", "D2", "D3"]);
    expect(screen.getByTestId("map-legend")).toHaveTextContent("Not defined: baseline is zero (2)");
    expect(screen.getByTestId("map-legend")).toHaveTextContent("No verified data (1)");
    act(() => engine.props.onFeatureHover!({ code: "D1", name: "Alpha" }, { x: 5, y: 5 }));
    expect(screen.getByTestId("map-tooltip")).toHaveTextContent("Not defined: baseline is zero");
  });

  it("says when a result has no modelled interval, and does not hatch it", async () => {
    await show();
    expect(screen.queryByText(/no modelled interval/)).not.toBeInTheDocument();
    await pick("Harvested area");
    expect(screen.getByText(/no modelled interval/)).toBeInTheDocument();
    expect(engine.props.thematic!.uncertainCodes).toEqual([]);
    expect(screen.getByTestId("map-legend")).not.toHaveTextContent("not distinguishable");
  });

  it("does not offer national rows as district results", async () => {
    await show();
    await userEvent.setup().click(screen.getByRole("combobox", { name: "Result" }));
    expect(await screen.findByRole("option", { name: "Harvested area" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /National/ })).not.toBeInTheDocument();
  });

  it("always shows the note on coefficients, in both languages", async () => {
    const { unmount } = await show();
    expect(screen.getByText(NOTE)).toBeInTheDocument();
    unmount();
    window.localStorage.setItem("bdtwin_locale", "bn");
    await show();
    expect(screen.getByText(/অভিন্ন জাতীয় সহগ/)).toBeInTheDocument();
  });

  it("shows baseline, scenario and both intervals of a clicked district", async () => {
    await show();
    act(() => engine.props.onFeatureSelect!({ code: "D1", name: "Alpha" }));
    const table = screen.getByRole("table", { name: "Alpha" });
    const row = within(table).getByRole("row", { name: /Boro rice milled production/ });
    for (const text of ["100", "90", "-10", "85 – 95", "80 – 98"]) expect(row).toHaveTextContent(text);
    expect(within(table).getByRole("row", { name: /Subsidy/ })).toHaveTextContent("Not defined: baseline is zero");
    act(() => engine.props.onFeatureSelect!({ code: "D3", name: "Gamma" }));
    // Under the district and in the list of all districts.
    expect(screen.getAllByText("No yield is held.")).toHaveLength(2);
  });

  it("gives every district as text, which also selects it", async () => {
    const user = userEvent.setup();
    await show();
    await user.click(screen.getByText("Show as a table"));
    const row = screen.getByRole("row", { name: /Beta/ });
    expect(row).toHaveTextContent("-3");
    expect(row).toHaveTextContent("Change not distinguishable from zero");
    await user.click(within(row).getByRole("button", { name: "Beta" }));
    expect(engine.props.selectedCode).toBe("D2");
    expect(screen.getByRole("table", { name: "Beta" })).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = await show();
    act(() => engine.props.onFeatureSelect!({ code: "D1" }));
    const { violations } = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(violations.map((v) => v.id)).toEqual([]);
  });
});
