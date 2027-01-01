"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import type * as echarts from "echarts";

import { ProvenanceChart } from "@/components/charts/EChart";
import { DataNatureBadge, DemoBadge } from "@/components/ui/Badges";
import { formatValue } from "@/features/map/format";
import { browserPost } from "@/lib/api/browser";
import {
  envelope,
  scenarioCreateSchema,
  simulationRunSchema,
  type AdminUnit,
  type Crop,
  type ScenarioSummary,
  type SimulationRun,
} from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

import { DistrictResultsMap } from "./DistrictResultsMap";
import { CorrelatedErrorsNote, DeltaText, useDeltaText } from "./RunNotes";
import { isActive, useSimulationRun } from "./useSimulationRun";

/** Choices of area besides the districts. The first runs on one national baseline. */
const NATIONAL = "NATIONAL";
const ALL_DISTRICTS = "ALL_DISTRICTS";

/** The choice of area that stands for a saved scenario. */
const areaOf = (s: ScenarioSummary) => (s.scope === "all_districts" ? ALL_DISTRICTS : s.scope_code);

interface PresetSpec {
  id: string;
  label: string;
  name: string;
  adminCode: string;
  cropCode: string;
  targetPeriod: string;
  rainfallDelta: number;
  tempDelta: number;
  effTarget: number;
  areaDelta: number;
  subsidyPct: number;
  priceShock: number;
}

const PRESETS: PresetSpec[] = [
  {
    id: "barind-drought-eff",
    label: "Barind Drought + Efficient Irrigation",
    name: "Barind Drought (-20% Rain, +1.5°C) + Canal Lining (η=0.72)",
    adminCode: "BD5064",
    cropCode: "rice_boro",
    targetPeriod: "2026-27",
    rainfallDelta: -20,
    tempDelta: 1.5,
    effTarget: 0.72,
    areaDelta: 0,
    subsidyPct: 15,
    priceShock: 0,
  },
  {
    id: "coastal-heatwave",
    label: "Coastal +2.0°C Warming Stress",
    name: "Satkhira Dry-Season Heat Stress (+2.0°C, -15% Rain)",
    adminCode: "BD4087",
    cropCode: "rice_boro",
    targetPeriod: "2028-29",
    rainfallDelta: -15,
    tempDelta: 2.0,
    effTarget: 0.6,
    areaDelta: -5,
    subsidyPct: 0,
    priceShock: 10,
  },
  {
    id: "national-expansion",
    label: "National Boro Subsidy & Modernization",
    name: "National Boro Efficiency (η=0.75) + 25% Fertilizer Subsidy",
    adminCode: "NATIONAL",
    cropCode: "rice_boro",
    targetPeriod: "2032-33",
    rainfallDelta: 0,
    tempDelta: 1.0,
    effTarget: 0.75,
    areaDelta: 5,
    subsidyPct: 25,
    priceShock: 0,
  },
];

const TARGET_PERIODS = [
  { value: "2025-26", tag: "Near-term" },
  { value: "2026-27", tag: "Near-term" },
  { value: "2027-28", tag: "Near-term" },
  { value: "2028-29", tag: "Medium-term" },
  { value: "2029-30", tag: "Medium-term" },
  { value: "2030-31", tag: "Medium-term" },
  { value: "2032-33", tag: "2032-2035 Scenario" },
  { value: "2034-35", tag: "2032-2035 Scenario" },
];

/** ECharts puts tooltip text on the page as HTML. */
const echartsText = (text: string) =>
  text.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

interface Props {
  crops: Crop[];
  districts: AdminUnit[];
  initialScenarios: ScenarioSummary[];
  initialRun: SimulationRun | null;
  initialError?: string | null;
}

export function ScenarioLabWorkspace({ crops, districts, initialScenarios, initialRun, initialError = null }: Props) {
  const { t, locale, formatPlaceName } = useLocale();
  const deltaText = useDeltaText();
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>(initialScenarios);
  const { run: activeRun, statuses, show: showRun, open: openRun, hasStalled, checkAgain } = useSimulationRun(initialRun);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(initialError);

  // Builder state
  const [name, setName] = useState<string>(PRESETS[0]!.name);
  const [adminCode, setAdminCode] = useState<string>(
    districts.some((d) => d.code === "BD5064") ? "BD5064" : "NATIONAL",
  );
  const [cropCode, setCropCode] = useState<string>(
    crops.find((c) => c.code === "rice_boro")?.code ?? crops[0]?.code ?? "rice_boro",
  );
  const [targetPeriod, setTargetPeriod] = useState<string>("2026-27");
  const [rainfallDelta, setRainfallDelta] = useState<number>(-20);
  const [tempDelta, setTempDelta] = useState<number>(1.5);
  const [effTarget, setEffTarget] = useState<number>(0.72);
  const [areaDelta, setAreaDelta] = useState<number>(0);
  const [subsidyPct, setSubsidyPct] = useState<number>(15);
  const [priceShock, setPriceShock] = useState<number>(0);
  const [seed, setSeed] = useState<number>(20261228);
  /** The saved scenario in the builder. A copy keeps its boundaries and the costs not shown here. */
  const [origin, setOrigin] = useState<ScenarioSummary | null>(null);

  /** The districts offered here are those of the current boundaries, so they do not fit others. */
  const standsOnOthers =
    origin !== null && origin.boundary_version !== null && origin.boundary_version !== districts[0]?.boundary_version;

  const applyPreset = (p: PresetSpec) => {
    setOrigin(null);
    setName(p.name);
    setAdminCode(
      p.adminCode === "NATIONAL" || districts.some((d) => d.code === p.adminCode)
        ? p.adminCode
        : "NATIONAL",
    );
    setCropCode(crops.some((c) => c.code === p.cropCode) ? p.cropCode : cropCode);
    setTargetPeriod(p.targetPeriod);
    setRainfallDelta(p.rainfallDelta);
    setTempDelta(p.tempDelta);
    setEffTarget(p.effTarget);
    setAreaDelta(p.areaDelta);
    setSubsidyPct(p.subsidyPct);
    setPriceShock(p.priceShock);
  };

  /** Fills the builder with a saved scenario. */
  const reopen = (scenario: ScenarioSummary) => {
    const number = (key: string, set: (value: number) => void) => {
      const value = scenario.parameters[key];
      if (typeof value === "number") set(value);
    };
    setOrigin(scenario);
    setName(scenario.name);
    setAdminCode(areaOf(scenario));
    setCropCode(scenario.crop_code);
    setTargetPeriod(scenario.target_period_label);
    number("rainfall_delta_pct", setRainfallDelta);
    number("temp_delta_c", setTempDelta);
    number("irrigation_efficiency_target", setEffTarget);
    number("irrigated_area_change_pct", setAreaDelta);
    number("fertilizer_subsidy_pct", setSubsidyPct);
    number("farm_gate_price_shock_pct", setPriceShock);
  };

  const handleRunScenario = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    const controls = {
      rainfall_delta_pct: rainfallDelta,
      temp_delta_c: tempDelta,
      irrigation_efficiency_target: effTarget,
      irrigated_area_change_pct: areaDelta,
      fertilizer_subsidy_pct: subsidyPct,
      farm_gate_price_shock_pct: priceShock,
    };
    const isUnchanged =
      origin !== null &&
      name.trim() === origin.name &&
      adminCode === areaOf(origin) &&
      cropCode === origin.crop_code &&
      targetPeriod === origin.target_period_label &&
      Object.entries(controls).every(([key, value]) => origin.parameters[key] === value);
    // One that records no boundaries cannot run itself; it becomes a new scenario on current ones.
    if (isUnchanged && origin.boundary_version !== null) {
      const res = await browserPost(`/scenarios/${origin.id}/runs`, { seed }, envelope(simulationRunSchema));
      setSubmitting(false);
      if (!res.ok) {
        setErrorMsg(res.status === 409 ? t("simBatchBusy") : res.message);
        return;
      }
      const run = res.data.data;
      setScenarios((prev) =>
        prev.map((s) => (s.id === origin.id ? { ...s, latest_run_id: run.id, latest_run_status: run.status } : s)),
      );
      showRun(run);
      return;
    }
    const version = origin?.boundary_version;
    const res = await browserPost(
      version ? `/scenarios?${new URLSearchParams({ boundary_version: version })}` : "/scenarios",
      {
        name: name.trim() || "Custom Policy Scenario",
        scope: adminCode === ALL_DISTRICTS ? "all_districts" : "single",
        admin_code: adminCode === NATIONAL || adminCode === ALL_DISTRICTS ? null : adminCode,
        crop_code: cropCode,
        target_period_label: targetPeriod,
        parameters: { ...origin?.parameters, ...controls },
        seed,
        run_immediately: true,
      },
      envelope(scenarioCreateSchema),
    );
    setSubmitting(false);
    if (!res.ok) {
      setErrorMsg(res.status === 409 ? t("simBatchBusy") : res.message);
      return;
    }
    const { scenario, run } = res.data.data;
    setScenarios((prev) => [scenario, ...prev.filter((s) => s.id !== scenario.id)]);
    if (run) showRun(run);
  };

  const loadExistingRun = async (runId: number) => {
    setErrorMsg(null);
    setErrorMsg(await openRun(runId));
  };

  const outputByCode = useMemo(() => {
    const m = new Map<string, SimulationRun["outputs"][number]>();
    for (const o of activeRun?.outputs ?? []) m.set(o.metric_code, o);
    return m;
  }, [activeRun]);

  const waterChartOption = useMemo<echarts.EChartsCoreOption>(() => {
    const wb = (activeRun?.water_balance_comparison ?? {}) as Record<string, number | undefined>;
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 56, right: 20, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: ["Crop water req. (ETc)", "Effective rainfall", "Gross irrigation"],
      },
      yAxis: { type: "value", name: "mm / season" },
      series: [
        {
          name: "Baseline",
          type: "bar",
          data: [
            wb.baseline_etc_mm ?? null,
            wb.baseline_effective_precip_mm ?? null,
            wb.baseline_gross_irrigation_mm ?? null,
          ],
          itemStyle: { color: "#64748b" },
        },
        {
          name: "Hypothetical scenario",
          type: "bar",
          data: [
            wb.scenario_etc_mm ?? null,
            wb.scenario_effective_precip_mm ?? null,
            wb.scenario_gross_irrigation_mm ?? null,
          ],
          itemStyle: { color: "#7c3aed" },
        },
      ],
    };
  }, [activeRun]);

  const deltaChartOption = useMemo<echarts.EChartsCoreOption>(() => {
    const tracked = [
      "yield_t_ha",
      "production_mt",
      "irrigation_volume_mcm",
      "gross_margin_bdt_ha",
      "national_rice_ssr_pct",
    ];
    const items = tracked
      .map((c) => outputByCode.get(c))
      .filter((x): x is NonNullable<typeof x> => Boolean(x));
    const label = (i: (typeof items)[number]) => i.metric_label.replace(" (user-assumed costs)", "");
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (points: { dataIndex: number }[]) =>
          points
            .flatMap((p) => items[p.dataIndex] ?? [])
            .map((i) => `${echartsText(label(i))}: ${deltaText(i)}`)
            .join("<br/>"),
      },
      grid: { left: 170, right: 24, top: 24, bottom: 28 },
      xAxis: { type: "value", name: "% change vs. baseline" },
      yAxis: {
        type: "category",
        // A change that is not defined has no bar, so the axis says why.
        data: items.map((i) => (i.delta_pct === null ? `${label(i)}\n${deltaText(i)}` : label(i))),
      },
      series: [
        {
          name: "Scenario Δ%",
          type: "bar",
          data: items.map((i) => ({
            value: i.delta_pct,
            itemStyle: { color: i.delta_pct !== null && i.delta_pct < 0 ? "#dc2626" : "#059669" },
          })),
        },
      ],
    };
  }, [outputByCode, deltaText]);

  const yieldOut = outputByCode.get("yield_t_ha");
  const prodOut = outputByCode.get("production_mt");
  const volOut = outputByCode.get("irrigation_volume_mcm");
  const marginOut = outputByCode.get("gross_margin_bdt_ha");
  const subsidyOut = outputByCode.get("fiscal_subsidy_outlay_m_bdt");
  const ssrOut = outputByCode.get("national_rice_ssr_pct");

  return (
    <div className="space-y-6" data-testid="scenario-lab-workspace">
      {/* Mandatory Hypothetical & Non-Causal Banner (SIM-04, SCI-05) */}
      <div
        data-testid="scenario-hypothetical-banner"
        className="rounded-lg border border-purple-300 bg-purple-50 p-3.5 text-xs text-purple-950"
      >
        <div className="flex flex-wrap items-center gap-2">
          <DataNatureBadge nature="scenario" />
          <span className="font-semibold">
            Hypothetical Policy Simulation — NOT a causal estimate (supports_causal_claims = false)
          </span>
        </div>
        <p className="mt-1">
          Every run is reproducible from its deterministic seed, dataset SHA-256 checksums, and
          explicit parameter assumptions, and is recorded in the append-only audit trail (`AUD-01`).
          Outputs are not scientifically peer-reviewed (`SCI-08`) or government-certified.
        </p>
      </div>

      <div className="grid gap-6 xl:grid-cols-12">
        {/* Left: DSS-03 Scenario Builder */}
        <form
          onSubmit={(e) => void handleRunScenario(e)}
          data-testid="scenario-builder-form"
          className="min-w-0 space-y-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm xl:col-span-5"
        >
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              1. Configure policy &amp; climate scenario
            </h2>
            <p className="text-xs text-slate-600">
              Pick a preset or adjust climate, irrigation, and subsidy levers below.
            </p>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => applyPreset(p)}
                className="rounded-full border border-purple-200 bg-purple-50 px-2.5 py-1 text-[11px] font-medium text-purple-900 hover:bg-purple-100"
              >
                {p.label}
              </button>
            ))}
          </div>

          {origin && (
            <div role="status" className="space-y-1.5 rounded border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-800">
              {origin.is_demo && <DemoBadge />}
              <p>
                {origin.boundary_version
                  ? t("simReopened", { name: origin.name, version: origin.boundary_version })
                  : t("simReopenedNoVersion", { name: origin.name })}
              </p>
              {origin.boundary_version && (
                <button
                  type="button"
                  onClick={() => {
                    if (adminCode !== ALL_DISTRICTS && !districts.some((d) => d.code === adminCode)) setAdminCode(NATIONAL);
                    setOrigin(null);
                  }}
                  className="font-semibold text-brand-800 underline"
                >
                  {t("simReopenedClear")}
                </button>
              )}
            </div>
          )}

          <label className="block text-xs">
            <span className="font-semibold text-slate-700">Scenario title</span>
            <input
              type="text"
              required
              minLength={3}
              maxLength={200}
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900"
            />
          </label>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Geography</span>
              <select
                value={adminCode}
                disabled={standsOnOthers}
                onChange={(e) => setAdminCode(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900"
              >
                {standsOnOthers ? (
                  <option value={adminCode}>{formatPlaceName(origin.scope_name_en, origin.scope_name_bn).label}</option>
                ) : (
                  <>
                    <option value={NATIONAL}>National (one combined baseline)</option>
                    <option value={ALL_DISTRICTS}>
                      {t("simAllDistricts", { count: formatValue(districts.length, locale) })}
                    </option>
                    {districts.map((d) => {
                      const fmt = formatPlaceName(d.name_en, d.name_bn);
                      return (
                        <option key={d.code} value={d.code}>
                          {fmt.label} ({d.code})
                        </option>
                      );
                    })}
                  </>
                )}
              </select>
            </label>

            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Crop season</span>
              <select
                value={cropCode}
                onChange={(e) => setCropCode(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900"
              >
                {crops.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name_en} ({c.season})
                  </option>
                ))}
              </select>
            </label>

            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Target horizon</span>
              <select
                value={targetPeriod}
                onChange={(e) => setTargetPeriod(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900"
              >
                {TARGET_PERIODS.map((tp) => (
                  <option key={tp.value} value={tp.value}>
                    {tp.value} ({tp.tag})
                  </option>
                ))}
              </select>
            </label>

            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Reproducibility seed (REPRO-01)</span>
              <input
                type="number"
                min={1}
                max={2147483647}
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value) || 20261228)}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono text-xs text-slate-900"
              />
            </label>
          </div>

          {/* Sliders */}
          <div className="space-y-3 border-t border-slate-100 pt-3 text-xs">
            <label className="block">
              <div className="flex justify-between">
                <span className="font-medium text-slate-700">Rainfall shock</span>
                <span className="font-mono font-semibold text-slate-900">
                  {rainfallDelta >= 0 ? `+${rainfallDelta}` : rainfallDelta}%
                </span>
              </div>
              <input
                type="range"
                min={-40}
                max={40}
                step={5}
                value={rainfallDelta}
                onChange={(e) => setRainfallDelta(Number(e.target.value))}
                className="mt-1 w-full accent-purple-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between">
                <span className="font-medium text-slate-700">Temperature shift</span>
                <span className="font-mono font-semibold text-slate-900">
                  {tempDelta >= 0 ? `+${tempDelta.toFixed(1)}` : tempDelta.toFixed(1)} °C
                </span>
              </div>
              <input
                type="range"
                min={-1}
                max={3.5}
                step={0.5}
                value={tempDelta}
                onChange={(e) => setTempDelta(Number(e.target.value))}
                className="mt-1 w-full accent-purple-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between">
                <span className="font-medium text-slate-700">
                  Irrigation efficiency target (baseline 0.60)
                </span>
                <span className="font-mono font-semibold text-slate-900">
                  η = {effTarget.toFixed(2)}
                </span>
              </div>
              <input
                type="range"
                min={0.45}
                max={0.85}
                step={0.01}
                value={effTarget}
                onChange={(e) => setEffTarget(Number(e.target.value))}
                className="mt-1 w-full accent-purple-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between">
                <span className="font-medium text-slate-700">Harvested area adjustment</span>
                <span className="font-mono font-semibold text-slate-900">
                  {areaDelta >= 0 ? `+${areaDelta}` : areaDelta}%
                </span>
              </div>
              <input
                type="range"
                min={-25}
                max={25}
                step={1}
                value={areaDelta}
                onChange={(e) => setAreaDelta(Number(e.target.value))}
                className="mt-1 w-full accent-purple-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between">
                <span className="font-medium text-slate-700">
                  Fertilizer subsidy (user-assumed cost)
                </span>
                <span className="font-mono font-semibold text-slate-900">{subsidyPct}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={50}
                step={5}
                value={subsidyPct}
                onChange={(e) => setSubsidyPct(Number(e.target.value))}
                className="mt-1 w-full accent-purple-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between">
                <span className="font-medium text-slate-700">Farm-gate price shock</span>
                <span className="font-mono font-semibold text-slate-900">
                  {priceShock >= 0 ? `+${priceShock}` : priceShock}%
                </span>
              </div>
              <input
                type="range"
                min={-30}
                max={30}
                step={5}
                value={priceShock}
                onChange={(e) => setPriceShock(Number(e.target.value))}
                className="mt-1 w-full accent-purple-700"
              />
            </label>
          </div>

          {errorMsg && (
            <p role="alert" className="rounded border border-red-300 bg-red-50 p-2.5 text-xs text-red-900">
              {errorMsg}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting || crops.length === 0}
            data-testid="run-scenario-btn"
            className="w-full rounded-md bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:bg-slate-400"
          >
            {submitting ? "Queueing simulation job…" : "Run deterministic policy simulation"}
          </button>

          {/* Saved Scenarios History */}
          {scenarios.length > 0 && (
            <div className="border-t border-slate-100 pt-3">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                Recent scenario runs ({scenarios.length})
              </h3>
              <ul className="mt-2 max-h-48 space-y-1.5 overflow-auto text-xs">
                {scenarios.map((s) => (
                  <li key={s.id}>
                    <button
                      type="button"
                      onClick={() => (s.latest_run_id ? void loadExistingRun(s.latest_run_id) : reopen(s))}
                      className={`w-full rounded border px-2.5 py-1.5 text-left transition ${
                        activeRun?.scenario_id === s.id
                          ? "border-purple-400 bg-purple-50"
                          : "border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-semibold text-slate-900">{s.name}</span>
                        {s.is_demo && <DemoBadge />}
                        <span className="shrink-0 font-mono text-[10px] uppercase text-slate-600">
                          {s.latest_run_id === null
                            ? t("simNotRunYet")
                            : (statuses[s.latest_run_id] ?? s.latest_run_status)}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-600">
                        {formatPlaceName(s.scope_name_en, s.scope_name_bn).label} · {s.crop_name_en} · {s.target_period_label}
                      </p>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </form>

        {/* Right: Baseline vs Scenario Results (SIM-05, DSS-07) */}
        <div className="min-w-0 space-y-4 xl:col-span-7">
          {!activeRun ? (
            <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-600">
              Configure parameters on the left and click{" "}
              <strong>Run deterministic policy simulation</strong> to compare baseline vs.
              hypothetical outcomes with 80%/95% uncertainty intervals.
            </div>
          ) : (
            <div data-testid="scenario-results-panel" className="space-y-4">
              {/* Run header + exports */}
              <div className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <DataNatureBadge nature="scenario" />
                    {activeRun.is_demo && <DemoBadge />}
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                      Run #{activeRun.id} · {activeRun.status}
                      {activeRun.execution_ms != null ? ` (${activeRun.execution_ms} ms)` : ""}
                    </span>
                    {activeRun.food_security_risk && (
                      <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold uppercase text-amber-900">
                        Food risk: {activeRun.food_security_risk}
                      </span>
                    )}
                  </div>
                  <h2 className="mt-1 text-base font-semibold text-slate-900">
                    {activeRun.scenario_name}
                  </h2>
                  <p className="text-xs text-slate-600">
                    {formatPlaceName(activeRun.scope_name_en, activeRun.scope_name_bn).label} ({activeRun.scope_code}) · {activeRun.crop_name_en} ·{" "}
                    {activeRun.target_period_label} · Seed{" "}
                    <code className="font-mono">{activeRun.seed}</code>
                  </p>
                </div>

                {activeRun.status === "succeeded" && (
                  <div className="flex flex-wrap gap-2">
                    <Link
                      href={`/reports/scenario/${activeRun.id}`}
                      data-testid="open-scenario-pdf-brief"
                      className="rounded-md bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800"
                    >
                      Print / PDF Policy Brief
                    </Link>
                    <a
                      href={`/api/v1/scenarios/runs/${activeRun.id}/brief`}
                      className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
                    >
                      Download Markdown
                    </a>
                  </div>
                )}
              </div>

              {isActive(activeRun) ? (
                <RunProgress run={activeRun} hasStalled={hasStalled} onCheckAgain={checkAgain} />
              ) : activeRun.status === "failed" ? (
                <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
                  Simulation failed: {activeRun.error_message}
                </div>
              ) : (
                <>
                  {/* 6 Key Trade-Off KPIs */}
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {[
                      { label: "Yield", out: yieldOut, fmt: (v: number) => v.toFixed(2) },
                      {
                        label: "Milled production",
                        out: prodOut,
                        fmt: (v: number) => Math.round(v).toLocaleString(),
                      },
                      {
                        label: "Gross irrigation vol.",
                        out: volOut,
                        fmt: (v: number) => v.toFixed(1),
                      },
                      {
                        label: "Est. gross margin",
                        out: marginOut,
                        fmt: (v: number) => Math.round(v).toLocaleString(),
                      },
                      {
                        label: "Subsidy fiscal cost",
                        out: subsidyOut,
                        fmt: (v: number) => v.toFixed(1),
                      },
                      { label: "National rice SSR", out: ssrOut, fmt: (v: number) => v.toFixed(2) },
                    ].map(({ label, out, fmt }) => (
                      <div
                        key={label}
                        className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm"
                      >
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                          {label}
                        </p>
                        <p className="mt-1 font-mono text-lg font-bold text-slate-900">
                          {out?.scenario_value != null ? fmt(out.scenario_value) : "—"}{" "}
                          <span className="text-xs font-normal text-slate-600">{out?.unit}</span>
                        </p>
                        <p className="text-[11px] text-slate-600">
                          Base: {out?.baseline_value != null ? fmt(out.baseline_value) : "—"} ·{" "}
                          <strong
                            className={
                              out?.delta_pct == null
                                ? "text-slate-700"
                                : out.delta_pct >= 0
                                  ? "text-emerald-700"
                                  : "text-red-700"
                            }
                          >
                            {out ? deltaText(out) : "—"}
                          </strong>
                        </p>
                        {out?.lower_95 != null && out?.upper_95 != null && (
                          <p className="mt-0.5 font-mono text-[10px] text-purple-800">
                            95% CI: [{fmt(out.lower_95)}, {fmt(out.upper_95)}]
                          </p>
                        )}
                      </div>
                    ))}
                  </div>

                  {activeRun.run_kind === "batch" && (
                    <>
                      {activeRun.national_null_reason ? (
                        <p className="text-sm text-slate-700">{activeRun.national_null_reason}</p>
                      ) : (
                        <CorrelatedErrorsNote />
                      )}
                      <DistrictResultsMap key={activeRun.id} runId={activeRun.id} />
                    </>
                  )}

                  {/* Charts */}
                  <div className="grid gap-4 lg:grid-cols-2">
                    <ProvenanceChart
                      testId="scenario-water-chart"
                      title="Water balance: Baseline vs. Scenario"
                      unit="mm / season"
                      natures={["estimated", "scenario"]}
                      citation={`Model ${activeRun.model_version_slug} · seed=${activeRun.seed}`}
                      option={waterChartOption}
                      heightClass="h-60"
                    />
                    <ProvenanceChart
                      testId="scenario-delta-chart"
                      title="Cross-sector trade-offs (% vs. Baseline)"
                      unit="%"
                      natures={["scenario"]}
                      citation="Hypothetical deterministic FAO-33 & food-balance accounting (non-causal)"
                      option={deltaChartOption}
                      heightClass="h-60"
                    />
                  </div>

                  {/* Full 10-Metric Uncertainty Table */}
                  <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                    <h3 id="national-results-title" className="text-sm font-semibold text-slate-900">
                      Complete baseline vs. scenario table (with 80% &amp; 95% intervals)
                    </h3>
                    <div
                      className="mt-2 overflow-x-auto"
                      tabIndex={0}
                      role="group"
                      aria-labelledby="national-results-title"
                    >
                      <table className="min-w-full divide-y divide-slate-200 text-xs">
                        <thead>
                          <tr className="bg-slate-50 text-left font-semibold text-slate-700">
                            <th className="px-2.5 py-2">Metric</th>
                            <th className="px-2.5 py-2">Unit</th>
                            <th className="px-2.5 py-2 text-right">Baseline</th>
                            <th className="px-2.5 py-2 text-right">Scenario</th>
                            <th className="px-2.5 py-2 text-right">Δ %</th>
                            <th className="px-2.5 py-2 text-right">95% Interval</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {activeRun.outputs.map((o) => (
                            <tr key={o.metric_code}>
                              <td className="px-2.5 py-1.5 font-medium text-slate-900">
                                {o.metric_label}
                              </td>
                              <td className="px-2.5 py-1.5 font-mono text-slate-600">{o.unit}</td>
                              <td className="px-2.5 py-1.5 text-right font-mono">
                                {o.baseline_value?.toLocaleString(undefined, {
                                  maximumFractionDigits: 2,
                                }) ?? "—"}
                              </td>
                              <td className="px-2.5 py-1.5 text-right font-mono font-semibold">
                                {o.scenario_value?.toLocaleString(undefined, {
                                  maximumFractionDigits: 2,
                                }) ?? "—"}
                              </td>
                              <td className="px-2.5 py-1.5 text-right font-mono">
                                <DeltaText delta={o} />
                              </td>
                              <td className="px-2.5 py-1.5 text-right font-mono text-[11px] text-purple-900">
                                {o.lower_95 != null && o.upper_95 != null
                                  ? `[${o.lower_95.toLocaleString(undefined, {
                                      maximumFractionDigits: 2,
                                    })}, ${o.upper_95.toLocaleString(undefined, {
                                      maximumFractionDigits: 2,
                                    })}]`
                                  : "—"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>

                  {/* Reproducibility & Limitations Drawer */}
                  <section className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs text-slate-800">
                    <h3 className="font-semibold text-slate-900">
                      Reproducibility metadata, assumptions &amp; limitations (REPRO-02)
                    </h3>
                    <p className="mt-1 font-mono text-[11px] text-slate-700">
                      model={activeRun.model_version_slug} · code={activeRun.code_version} · seed=
                      {activeRun.seed} · actor={activeRun.requested_by} ({activeRun.requested_role})
                    </p>
                    <div className="mt-2 grid gap-4 md:grid-cols-2">
                      <div>
                        <p className="font-semibold text-slate-900">Explicit assumptions</p>
                        <ul className="mt-1 list-disc space-y-0.5 pl-4">
                          {activeRun.assumptions.map((a) => (
                            <li key={a}>{a}</li>
                          ))}
                        </ul>
                      </div>
                      <div>
                        <p className="font-semibold text-amber-950">Limitations</p>
                        <ul className="mt-1 list-disc space-y-0.5 pl-4 text-amber-950">
                          {activeRun.limitations.map((l) => (
                            <li key={l}>{l}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </section>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function RunProgress({
  run,
  hasStalled,
  onCheckAgain,
}: {
  run: SimulationRun;
  hasStalled: boolean;
  onCheckAgain: () => void;
}) {
  const { t, locale } = useLocale();
  const { districts_total: total, districts_failed: failed } = run;
  const finished = run.districts_done ?? 0; // failures included
  // Zero until the worker has split the run into districts.
  const text = total
    ? t("simProgress", {
        done: formatValue(finished, locale),
        total: formatValue(total, locale),
        failed: formatValue(failed ?? 0, locale),
      })
    : null;
  return (
    <div className="space-y-3 rounded-lg border border-sky-200 bg-sky-50 p-6 text-center text-sm text-sky-900">
      <p>Executing 1,000-draw Monte Carlo simulation on Redis background worker…</p>
      {text && total && (
        <div>
          <div
            role="progressbar"
            aria-label={text}
            aria-valuemin={0}
            aria-valuemax={total}
            aria-valuenow={finished}
            className="mx-auto h-2 max-w-sm overflow-hidden rounded-full bg-sky-200"
          >
            <div className="h-full bg-sky-800" style={{ width: `${(finished / total) * 100}%` }} />
          </div>
          <p className="mt-2 tabular-nums">{text}</p>
        </div>
      )}
      {hasStalled && (
        <div role="status" className="space-y-2">
          <p>{t("simStillGoing")}</p>
          <button
            type="button"
            onClick={onCheckAgain}
            className="rounded-md border border-sky-800 bg-white px-3 py-1.5 font-semibold text-sky-900 hover:bg-sky-100"
          >
            {t("simCheckAgain")}
          </button>
        </div>
      )}
    </div>
  );
}
