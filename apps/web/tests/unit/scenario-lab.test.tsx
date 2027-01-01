import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const setOption = vi.hoisted(() => vi.fn());
vi.mock("echarts", () => ({ init: () => ({ setOption, resize: vi.fn(), dispose: vi.fn() }) }));
vi.mock("@/features/scenarios/DistrictResultsMap", () => ({
  DistrictResultsMap: ({ runId }: { runId: number }) => <div data-testid="district-results">map of run {runId}</div>,
}));

import { ScenarioLabWorkspace } from "@/features/scenarios/ScenarioLabWorkspace";
import type { AdminUnit, Crop, ScenarioSummary, SimulationRun } from "@/lib/api/schemas";
import { LocaleProvider } from "@/lib/i18n/LocaleContext";

const meta = { request_id: "r", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };
const output = (code: string, over: object = {}) => ({
  metric_code: code,
  metric_label: code,
  unit: "t",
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
  ...over,
});
const run = (over: object = {}) =>
  ({
    id: 4,
    run_kind: "batch",
    districts_total: 64,
    districts_done: 0,
    districts_failed: 0,
    national_null_reason: null,
    scenario_id: 1,
    scenario_slug: "s",
    scenario_name: "Dry season",
    scope_code: "ALL_DISTRICTS",
    scope_name_en: "All 64 districts (run separately)",
    scope_name_bn: null,
    crop_code: "rice_boro",
    crop_name_en: "Boro rice",
    target_period_label: "2026-27",
    horizon_type: "near_term_2026_2028",
    status: "running",
    seed: 1,
    code_version: "c",
    model_version_slug: "m",
    dataset_checksums: {},
    execution_ms: null,
    started_at: null,
    finished_at: null,
    error_message: null,
    requested_by: "x",
    requested_role: "policy_analyst",
    data_nature: "scenario",
    is_hypothetical: true,
    is_demo: false,
    supports_causal_claims: false,
    parameters: {},
    assumptions: [],
    limitations: [],
    water_balance_comparison: null,
    food_security_risk: null,
    outputs: [],
    ...over,
  }) as unknown as SimulationRun;
const DONE = { status: "succeeded", districts_done: 64, outputs: [output("production_mt"), output("yield_t_ha")] };
const scenario = (over: object = {}) =>
  ({
    id: 1,
    scope: "all_districts",
    boundary_version: "v1",
    slug: "s",
    name: "Saved plan",
    description: null,
    scope_code: "ALL_DISTRICTS",
    scope_name_en: "All 64 districts (run separately)",
    scope_name_bn: null,
    crop_code: "rice_boro",
    crop_name_en: "Boro rice",
    target_period_label: "2029-30",
    horizon_type: "medium_term_2029_2031",
    parameters: {
      rainfall_delta_pct: -10,
      temp_delta_c: 2,
      irrigation_efficiency_target: 0.7,
      irrigated_area_change_pct: 3,
      fertilizer_subsidy_pct: 20,
      farm_gate_price_shock_pct: 5,
    },
    assumptions: [],
    created_by: "x",
    created_role: "policy_analyst",
    created_at: "2026-01-01T00:00:00Z",
    data_nature: "scenario",
    is_hypothetical: true,
    is_demo: false,
    latest_run_id: null,
    latest_run_status: null,
    ...over,
  }) as unknown as ScenarioSummary;
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(status < 400 ? { data, meta } : data), {
    status,
    headers: { "content-type": "application/json" },
  });

const gets: string[] = [];
const posts: Record<string, unknown>[] = [];
const postUrls: string[] = [];
let answers: (id: number) => Response | Promise<Response>;
let onPost: () => Response;

const show = (initialRun: SimulationRun | null = null, scenarios: ScenarioSummary[] = []) =>
  render(
    <LocaleProvider>
      <ScenarioLabWorkspace
        crops={[{ code: "rice_boro", name_en: "Boro rice", season: "rabi" } as Crop]}
        districts={[{ code: "BD5064", name_en: "Naogaon", name_bn: null, boundary_version: "v1" } as AdminUnit]}
        initialScenarios={scenarios}
        initialRun={initialRun}
      />
    </LocaleProvider>,
  );
const pass = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

describe("Scenario Lab runs", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    window.localStorage.clear();
    gets.length = 0;
    posts.length = 0;
    postUrls.length = 0;
    setOption.mockReset();
    answers = () => json(run());
    onPost = () => json({ scenario: scenario(), run: run({ status: "queued" }) });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        if (init?.method === "POST") {
          postUrls.push(String(input));
          posts.push(JSON.parse(String(init.body)) as Record<string, unknown>);
          return onPost();
        }
        gets.push(String(input));
        return answers(Number(/runs\/(\d+)/.exec(String(input))![1]));
      }),
    );
  });
  afterEach(() => vi.useRealTimers());

  it("keeps updating after 25 polls and reaches the results", async () => {
    answers = () => json(gets.length > 30 ? run(DONE) : run({ districts_done: gets.length }));
    show(run());
    await pass(200_000);
    expect(gets.length).toBe(31);
    expect(screen.getByTestId("district-results")).toHaveTextContent("map of run 4");
  });

  it("slows down from half a second to five, one request at a time", async () => {
    let release: (r: Response) => void = () => {};
    answers = () => new Promise((resolve) => (release = resolve));
    show(run());
    await pass(500);
    expect(gets).toHaveLength(1);
    await pass(30_000);
    expect(gets).toHaveLength(1);
    answers = () => json(run());
    await act(async () => release(json(run())));
    await pass(60_000);
    const before = gets.length;
    await pass(50_000);
    expect(gets.length - before).toBe(10);
  });

  it("stops when the page closes and when another run is opened", async () => {
    answers = (id) => json(id === 4 ? run() : run({ id: 9, ...DONE }));
    const { unmount } = show(run(), [scenario({ latest_run_id: 9, latest_run_status: "succeeded", name: "Other" })]);
    await pass(600);
    fireEvent.click(screen.getByRole("button", { name: /Other/ }));
    await pass(100);
    gets.length = 0;
    await pass(30_000);
    expect(gets).toEqual([]);
    unmount();

    const second = show(run());
    await pass(600);
    second.unmount();
    gets.length = 0;
    await pass(30_000);
    expect(gets).toEqual([]);
  });

  it("never lets a late answer for an old run replace the open one", async () => {
    const waiting: ((r: Response) => void)[] = [];
    answers = (id) => (id === 4 ? new Promise((resolve) => waiting.push(resolve)) : json(run({ id: 9, scenario_name: "Newer", ...DONE })));
    show(run(), [scenario({ latest_run_id: 9, latest_run_status: "succeeded", name: "Other" })]);
    await pass(600);
    fireEvent.click(screen.getByRole("button", { name: /Other/ }));
    await pass(100);
    await act(async () => waiting.forEach((resolve) => resolve(json(run({ scenario_name: "Older" })))));
    expect(screen.getByRole("heading", { name: "Newer" })).toBeInTheDocument();
  });

  it("says after ten minutes that the run is still going, and checks again on request", async () => {
    show(run({ districts_done: 12 }));
    await pass(10 * 60_000 + 6_000);
    expect(screen.getByText(/still going/)).toBeInTheDocument();
    gets.length = 0;
    await pass(30_000);
    expect(gets).toEqual([]);
    answers = () => json(run(DONE));
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    await pass(1_000);
    expect(screen.getByTestId("district-results")).toBeInTheDocument();
  });

  it("keeps the final status of a run in the list after another is opened", async () => {
    answers = (id) => json(run({ ...DONE, id, scenario_id: id === 4 ? 1 : 2 }));
    const other = scenario({ id: 2, latest_run_id: 9, latest_run_status: "succeeded", name: "Other" });
    show(run({ status: "queued" }), [scenario({ latest_run_id: 4, latest_run_status: "queued" }), other]);
    await pass(1_000);
    fireEvent.click(screen.getByRole("button", { name: /Other/ }));
    await pass(100);
    expect(screen.getByRole("button", { name: /Saved plan/ })).toHaveTextContent("succeeded");
  });

  it("shows how many districts are done, counting failures once", () => {
    show(run({ districts_done: 20, districts_failed: 1 }));
    expect(screen.getByText("20 of 64 districts finished, 1 failed")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "20");
  });

  it("shows no count before the run has been split into districts", () => {
    show(run({ status: "queued", districts_total: 0 }));
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    expect(screen.queryByText(/of 0 districts/)).not.toBeInTheDocument();
  });

  it("posts the scope for all districts", async () => {
    show();
    fireEvent.change(screen.getByLabelText("Geography"), { target: { value: "ALL_DISTRICTS" } });
    fireEvent.click(screen.getByTestId("run-scenario-btn"));
    await pass(10);
    expect(posts[0]).toMatchObject({ scope: "all_districts", admin_code: null });
  });

  describe("a saved scenario that is reopened", () => {
    const COSTS = {
      baseline_farm_gate_price_bdt_kg: 41,
      baseline_fertilizer_cost_bdt_ha: 20000,
      baseline_other_input_cost_bdt_ha: 90000,
    };
    const old = () =>
      scenario({ boundary_version: "v0", parameters: { ...scenario().parameters, ...COSTS } });
    const reopen = (saved = old()) => {
      show(null, [saved]);
      fireEvent.click(screen.getByRole("button", { name: /Saved plan/ }));
    };
    const submit = async () => {
      fireEvent.click(screen.getByTestId("run-scenario-btn"));
      await pass(10);
    };

    it("runs as it is when nothing was changed", async () => {
      onPost = () => json(run({ id: 12, status: "queued" }));
      reopen();
      await submit();
      expect(postUrls).toEqual(["/api/v1/scenarios/1/runs"]);
      expect(screen.getByRole("button", { name: /Saved plan/ })).toHaveTextContent("queued");
    });

    it("keeps its boundaries and cost assumptions in a changed copy", async () => {
      reopen();
      expect(screen.getByText(/made for boundaries v0/)).toBeInTheDocument();
      fireEvent.change(screen.getByLabelText(/Scenario title/), { target: { value: "Changed" } });
      await submit();
      expect(postUrls).toEqual(["/api/v1/scenarios?boundary_version=v0"]);
      expect(posts[0]!.parameters).toMatchObject({ ...COSTS, temp_delta_c: 2 });
    });

    it("moves to the current boundaries only when asked", async () => {
      reopen();
      fireEvent.click(screen.getByRole("button", { name: /Use the current boundaries/ }));
      await submit();
      expect(postUrls).toEqual(["/api/v1/scenarios"]);
      expect(posts[0]!.parameters).not.toHaveProperty("baseline_farm_gate_price_bdt_kg");
    });

    it("keeps the area fixed while it stands on other boundaries", () => {
      reopen(scenario({ boundary_version: "v0", scope_name_en: "All demo districts (run separately)", is_demo: true }));
      const area = screen.getByLabelText("Geography");
      expect(area).toBeDisabled();
      expect(area).toHaveDisplayValue("All demo districts (run separately)");
      expect(screen.getAllByText(/Demo · synthetic/)).toHaveLength(2); // in the list and in the builder
      fireEvent.click(screen.getByRole("button", { name: /Use the current boundaries/ }));
      expect(area).toBeEnabled();
      expect(area).toHaveDisplayValue(/All 1 districts/);
    });

    it("lets the area be changed on the current boundaries", () => {
      reopen(scenario());
      expect(screen.getByLabelText("Geography")).toBeEnabled();
    });

    it("names a district that the current boundaries do not have", () => {
      reopen(scenario({ scope: "single", scope_code: "OLD1", scope_name_en: "Old district", boundary_version: "v0" }));
      expect(screen.getByLabelText("Geography")).toHaveDisplayValue(/Old district/);
    });
  });

  it("marks a run on synthetic data", () => {
    show(run({ ...DONE, is_demo: true }));
    expect(screen.getByText(/Demo · synthetic/)).toBeInTheDocument();
  });

  it("explains that another batch is running", async () => {
    onPost = () => json({ error: { code: "conflict", message: "raw", details: [], request_id: null } }, 409);
    show();
    fireEvent.click(screen.getByTestId("run-scenario-btn"));
    await pass(10);
    expect(screen.getByRole("alert")).toHaveTextContent(/Another all-district run is still going/);
  });

  it("labels a saved all-district scenario that never ran, and reopens it with its settings", () => {
    show(null, [scenario()]);
    const saved = screen.getByRole("button", { name: /Saved plan/ });
    expect(saved).toHaveTextContent("All 64 districts");
    expect(saved).toHaveTextContent(/not run yet/i);
    fireEvent.click(saved);
    expect(screen.getByLabelText("Geography")).toHaveValue("ALL_DISTRICTS");
    expect(screen.getByLabelText("Scenario title")).toHaveValue("Saved plan");
    expect(screen.getByLabelText("Target horizon")).toHaveValue("2029-30");
    expect(screen.getByLabelText(/Temperature shift/)).toHaveValue("2");
  });

  it("does not draw or print an undefined change as zero", () => {
    const zero = output("irrigation_volume_mcm", {
      baseline_value: 0,
      delta_pct: null,
      delta_pct_null_reason: "baseline_zero",
    });
    show(run({ ...DONE, outputs: [output("yield_t_ha", { delta_pct: 0 }), zero] }));
    type Option = {
      tooltip: { formatter?: (p: unknown) => string };
      yAxis: { data?: string[] };
      series: { name: string; data: { value: number | null }[] }[];
    };
    const option = setOption.mock.calls.map((c) => c[0] as Option).find((o) => o.series[0]?.name === "Scenario Δ%")!;
    expect(option.series[0]!.data.map((d) => d.value)).toEqual([0, null]);
    expect(option.yAxis.data![1]).toContain("Not defined: baseline is zero");
    expect(option.tooltip.formatter!([{ dataIndex: 1 }])).toContain("Not defined: baseline is zero");
    expect(option.tooltip.formatter!([{ dataIndex: 0 }])).toContain("0%");
    expect(within(screen.getByRole("row", { name: /irrigation_volume_mcm/ })).getByText("Not defined: baseline is zero")).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /yield_t_ha/ })).toHaveTextContent("0%");
  });

  it("leaves missing water figures out of the chart", () => {
    show(run({ ...DONE, water_balance_comparison: { baseline_etc_mm: 800 } }));
    const option = setOption.mock.calls
      .map((c) => c[0] as { series: { name: string; data: unknown[] }[] })
      .find((o) => o.series.some((s) => s.name === "Baseline"))!;
    expect(option.series[0]!.data).toEqual([800, null, null]);
  });

  it("explains the national interval, or why there is no national total", () => {
    const { unmount } = show(run(DONE));
    expect(screen.getByText(/district errors are treated as fully correlated/)).toBeInTheDocument();
    unmount();
    show(run({ ...DONE, districts_failed: 2, national_null_reason: "2 of 64 districts failed, so there is no national total." }));
    expect(screen.getByText(/2 of 64 districts failed/)).toBeInTheDocument();
  });

  it("does not show the district map for a run of one area", () => {
    show(run({ ...DONE, run_kind: "single", districts_total: null, districts_done: null, districts_failed: null }));
    expect(screen.queryByTestId("district-results")).not.toBeInTheDocument();
    expect(screen.queryByText(/fully correlated/)).not.toBeInTheDocument();
  });
});
