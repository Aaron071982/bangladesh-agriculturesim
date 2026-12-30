"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import type * as echarts from "echarts";

import { ProvenanceChart } from "@/components/charts/EChart";
import { DataNatureBadge } from "@/components/ui/Badges";
import { browserGet, browserPost } from "@/lib/api/browser";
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

interface Props {
  crops: Crop[];
  districts: AdminUnit[];
  initialScenarios: ScenarioSummary[];
  initialRun: SimulationRun | null;
}

export function ScenarioLabWorkspace({ crops, districts, initialScenarios, initialRun }: Props) {
  const { formatPlaceName } = useLocale();
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>(initialScenarios);
  const [activeRun, setActiveRun] = useState<SimulationRun | null>(initialRun);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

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

  const pollTimer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (pollTimer.current) clearInterval(pollTimer.current);
    };
  }, []);

  const applyPreset = (p: PresetSpec) => {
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

  const pollRunUntilComplete = (runId: number) => {
    if (pollTimer.current) clearInterval(pollTimer.current);
    let attempts = 0;
    pollTimer.current = setInterval(() => {
      attempts += 1;
      void browserGet(`/scenarios/runs/${runId}`, envelope(simulationRunSchema)).then((res) => {
        if (!res.ok) return;
        const r = res.data.data;
        setActiveRun(r);
        if (r.status === "succeeded" || r.status === "failed" || attempts >= 25) {
          if (pollTimer.current) clearInterval(pollTimer.current);
          pollTimer.current = null;
          setScenarios((prev) =>
            prev.map((s) =>
              s.id === r.scenario_id
                ? { ...s, latest_run_id: r.id, latest_run_status: r.status }
                : s,
            ),
          );
        }
      });
    }, 500);
  };

  const handleRunScenario = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    const res = await browserPost(
      "/scenarios",
      {
        name: name.trim() || "Custom Policy Scenario",
        admin_code: adminCode === "NATIONAL" ? null : adminCode,
        crop_code: cropCode,
        target_period_label: targetPeriod,
        parameters: {
          rainfall_delta_pct: rainfallDelta,
          temp_delta_c: tempDelta,
          irrigation_efficiency_target: effTarget,
          irrigated_area_change_pct: areaDelta,
          fertilizer_subsidy_pct: subsidyPct,
          farm_gate_price_shock_pct: priceShock,
        },
        seed,
        run_immediately: true,
      },
      envelope(scenarioCreateSchema),
    );
    setSubmitting(false);
    if (!res.ok) {
      setErrorMsg(res.message);
      return;
    }
    const { scenario, run } = res.data.data;
    setScenarios((prev) => [scenario, ...prev.filter((s) => s.id !== scenario.id)]);
    if (run) {
      setActiveRun(run);
      if (run.status === "queued" || run.status === "running") {
        pollRunUntilComplete(run.id);
      }
    }
  };

  const loadExistingRun = async (runId: number) => {
    setErrorMsg(null);
    const res = await browserGet(`/scenarios/runs/${runId}`, envelope(simulationRunSchema));
    if (res.ok) {
      setActiveRun(res.data.data);
    } else {
      setErrorMsg(res.message);
    }
  };

  const outputByCode = useMemo(() => {
    const m = new Map<string, SimulationRun["outputs"][number]>();
    for (const o of activeRun?.outputs ?? []) m.set(o.metric_code, o);
    return m;
  }, [activeRun]);

  const waterChartOption = useMemo<echarts.EChartsCoreOption>(() => {
    const wb = (activeRun?.water_balance_comparison ?? {}) as Record<string, number>;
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
            wb.baseline_etc_mm ?? 0,
            wb.baseline_effective_precip_mm ?? 0,
            wb.baseline_gross_irrigation_mm ?? 0,
          ],
          itemStyle: { color: "#64748b" },
        },
        {
          name: "Hypothetical scenario",
          type: "bar",
          data: [
            wb.scenario_etc_mm ?? 0,
            wb.scenario_effective_precip_mm ?? 0,
            wb.scenario_gross_irrigation_mm ?? 0,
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
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      grid: { left: 170, right: 24, top: 24, bottom: 28 },
      xAxis: { type: "value", name: "% change vs. baseline" },
      yAxis: {
        type: "category",
        data: items.map((i) => i.metric_label.replace(" (user-assumed costs)", "")),
      },
      series: [
        {
          name: "Scenario Δ%",
          type: "bar",
          data: items.map((i) => ({
            value: i.delta_pct ?? 0,
            itemStyle: { color: (i.delta_pct ?? 0) >= 0 ? "#059669" : "#dc2626" },
          })),
        },
      ],
    };
  }, [outputByCode]);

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
          className="space-y-4 rounded-lg border border-slate-200 bg-surface p-4 shadow-sm xl:col-span-5"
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
                onChange={(e) => setAdminCode(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 bg-surface px-2 py-1.5 text-xs text-slate-900"
              >
                <option value="NATIONAL">National (all 64 districts)</option>
                {districts.map((d) => {
                  const fmt = formatPlaceName(d.name_en, d.name_bn);
                  return (
                    <option key={d.code} value={d.code}>
                      {fmt.label} ({d.code})
                    </option>
                  );
                })}
              </select>
            </label>

            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Crop season</span>
              <select
                value={cropCode}
                onChange={(e) => setCropCode(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 bg-surface px-2 py-1.5 text-xs text-slate-900"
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
                className="mt-1 w-full rounded border border-slate-300 bg-surface px-2 py-1.5 text-xs text-slate-900"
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
            <p className="rounded border border-red-300 bg-red-50 p-2.5 text-xs text-red-900">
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
                      disabled={!s.latest_run_id}
                      onClick={() => s.latest_run_id && void loadExistingRun(s.latest_run_id)}
                      className={`w-full rounded border px-2.5 py-1.5 text-left transition ${
                        activeRun?.scenario_id === s.id
                          ? "border-purple-400 bg-purple-50"
                          : "border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-semibold text-slate-900">{s.name}</span>
                        <span className="shrink-0 font-mono text-[10px] uppercase text-slate-600">
                          {s.latest_run_status ?? "draft"}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-600">
                        {s.scope_name_en} · {s.crop_name_en} · {s.target_period_label}
                      </p>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </form>

        {/* Right: Baseline vs Scenario Results (SIM-05, DSS-07) */}
        <div className="space-y-4 xl:col-span-7">
          {!activeRun ? (
            <div className="rounded-lg border border-dashed border-slate-300 bg-surface p-10 text-center text-sm text-slate-600">
              Configure parameters on the left and click{" "}
              <strong>Run deterministic policy simulation</strong> to compare baseline vs.
              hypothetical outcomes with 80%/95% uncertainty intervals.
            </div>
          ) : (
            <div data-testid="scenario-results-panel" className="space-y-4">
              {/* Run header + exports */}
              <div className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <DataNatureBadge nature="scenario" />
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
                    {activeRun.scope_name_en} ({activeRun.scope_code}) · {activeRun.crop_name_en} ·{" "}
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

              {activeRun.status === "queued" || activeRun.status === "running" ? (
                <div className="rounded-lg border border-sky-200 bg-sky-50 p-6 text-center text-sm text-sky-900">
                  Executing 1,000-draw Monte Carlo simulation on Redis background worker…
                </div>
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
                        className="rounded-lg border border-slate-200 bg-surface p-3 shadow-sm"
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
                              (out?.delta_pct ?? 0) >= 0 ? "text-emerald-700" : "text-red-700"
                            }
                          >
                            {out?.delta_pct != null
                              ? `${out.delta_pct >= 0 ? "+" : ""}${out.delta_pct}%`
                              : "n/a"}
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
                  <section className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
                    <h3 className="text-sm font-semibold text-slate-900">
                      Complete baseline vs. scenario table (with 80% &amp; 95% intervals)
                    </h3>
                    <div className="mt-2 overflow-x-auto">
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
                                {o.delta_pct != null
                                  ? `${o.delta_pct >= 0 ? "+" : ""}${o.delta_pct}%`
                                  : "—"}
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
