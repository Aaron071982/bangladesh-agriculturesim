"use client";

import { useEffect, useMemo, useState } from "react";
import type * as echarts from "echarts";

import { ProvenanceChart } from "@/components/charts/EChart";
import { DataNatureBadge, StatusBadge } from "@/components/ui/Badges";
import { Card } from "@/components/ui/Panel";
import type {
  AdminUnit,
  AlertsSummary,
  EnsembleSensitivity,
  ExplainabilityReport,
  ResourceOptimization,
  TimelineSeries,
} from "@/lib/api/schemas";

type TabId = "alerts" | "explain" | "timeline" | "optimize" | "sensitivity";

interface Props {
  districts: AdminUnit[];
  initialAlerts: AlertsSummary | null;
  initialExplain: ExplainabilityReport | null;
  initialTimeline: TimelineSeries | null;
  initialOptimize: ResourceOptimization | null;
  initialSensitivity: EnsembleSensitivity | null;
  initialSensitivityError?: string | null;
}

function severityTone(sev: string): "error" | "warn" | "neutral" {
  if (sev === "critical") return "error";
  if (sev === "warning") return "warn";
  return "neutral";
}

export function AdvancedAnalyticsWorkspace({
  districts,
  initialAlerts,
  initialExplain,
  initialTimeline,
  initialOptimize,
  initialSensitivity,
  initialSensitivityError = null,
}: Props) {
  const [tab, setTab] = useState<TabId>("alerts");

  // Alerts filters
  const [alertCategory, setAlertCategory] = useState<string>("all");
  const [alertSeverity, setAlertSeverity] = useState<string>("all");

  // Explainability state
  const [explainCode, setExplainCode] = useState<string>(
    initialExplain?.admin_code ?? districts[0]?.code ?? "BD5064",
  );
  const [explainData, setExplainData] = useState<ExplainabilityReport | null>(initialExplain);
  const [explainLoading, setExplainLoading] = useState(false);

  // Timeline playback state
  const years = useMemo(() => initialTimeline?.years ?? [], [initialTimeline]);
  const [yearIdx, setYearIdx] = useState<number>(Math.max(0, years.length - 1));
  const [playing, setPlaying] = useState(false);

  // Optimizer state
  const [waterBudgetPct, setWaterBudgetPct] = useState<number>(
    initialOptimize?.water_budget_pct ?? 95,
  );
  const [equityFloorPct, setEquityFloorPct] = useState<number>(
    initialOptimize?.min_equity_floor_pct ?? 80,
  );
  const [subsidyBudget, setSubsidyBudget] = useState<number>(
    initialOptimize?.subsidy_budget_m_bdt ?? 5000,
  );
  const [objective, setObjective] = useState<"production" | "water_productivity" | "farm_income">(
    initialOptimize?.objective ?? "production",
  );
  const [optData, setOptData] = useState<ResourceOptimization | null>(initialOptimize);
  const [optLoading, setOptLoading] = useState(false);

  // Sensitivity state
  const [sensSamples, setSensSamples] = useState<number>(initialSensitivity?.n_samples ?? 80);
  const [sensSeed, setSensSeed] = useState<number>(initialSensitivity?.seed ?? 20261230);
  const [sensData, setSensData] = useState<EnsembleSensitivity | null>(initialSensitivity);
  const [sensLoading, setSensLoading] = useState(false);
  const [sensError, setSensError] = useState<string | null>(initialSensitivityError);

  useEffect(() => {
    if (!playing || years.length <= 1) return;
    const timer = window.setInterval(() => {
      setYearIdx((prev) => (prev + 1) % years.length);
    }, 1100);
    return () => window.clearInterval(timer);
  }, [playing, years.length]);

  const filteredAlerts = useMemo(() => {
    if (!initialAlerts) return [];
    return initialAlerts.alerts.filter(
      (a) =>
        (alertCategory === "all" || a.category === alertCategory) &&
        (alertSeverity === "all" || a.severity === alertSeverity),
    );
  }, [initialAlerts, alertCategory, alertSeverity]);

  async function refreshExplain(code: string) {
    setExplainCode(code);
    setExplainLoading(true);
    try {
      const res = await fetch(
        `/api/v1/analytics/explain/${encodeURIComponent(code)}?crop_code=rice_boro`,
      );
      if (res.ok) {
        const json = (await res.json()) as { data?: ExplainabilityReport };
        if (json.data) setExplainData(json.data);
      }
    } finally {
      setExplainLoading(false);
    }
  }

  async function runOptimizer() {
    setOptLoading(true);
    try {
      const qs = new URLSearchParams({
        crop_code: "rice_boro",
        objective,
        water_budget_pct: String(waterBudgetPct),
        min_equity_floor_pct: String(Math.min(equityFloorPct, waterBudgetPct)),
        subsidy_budget_m_bdt: String(subsidyBudget),
      });
      const res = await fetch(`/api/v1/analytics/optimize?${qs.toString()}`);
      if (res.ok) {
        const json = (await res.json()) as { data?: ResourceOptimization };
        if (json.data) setOptData(json.data);
      }
    } finally {
      setOptLoading(false);
    }
  }

  async function runSensitivity() {
    setSensLoading(true);
    setSensError(null);
    try {
      const qs = new URLSearchParams({
        crop_code: "rice_boro",
        n_samples: String(sensSamples),
        seed: String(sensSeed),
      });
      const res = await fetch(`/api/v1/analytics/sensitivity?${qs.toString()}`);
      if (res.ok) {
        const json = (await res.json()) as { data?: EnsembleSensitivity };
        if (json.data) setSensData(json.data);
      } else {
        const body = (await res.json().catch(() => null)) as { error?: { message?: string } } | null;
        setSensData(null);
        setSensError(body?.error?.message ?? `The sweep failed (HTTP ${res.status}).`);
      }
    } catch {
      setSensData(null);
      setSensError("The API could not be reached.");
    } finally {
      setSensLoading(false);
    }
  }

  const explainOption: echarts.EChartsCoreOption = useMemo(() => {
    const rows = explainData?.contributions ?? [];
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      grid: { left: 210, right: 32, top: 16, bottom: 32 },
      xAxis: { type: "value", name: "t/ha" },
      yAxis: {
        type: "category",
        data: rows.map((r) => r.driver_label),
        inverse: true,
      },
      series: [
        {
          name: "Attribution (t/ha)",
          type: "bar",
          data: rows.map((r) => ({
            value: r.contribution_t_ha,
            itemStyle: {
              color:
                r.contribution_t_ha > 0
                  ? "#059669"
                  : r.contribution_t_ha < 0
                    ? "#dc2626"
                    : "#64748b",
            },
          })),
        },
      ],
    };
  }, [explainData]);

  const timelineOption: echarts.EChartsCoreOption = useMemo(() => {
    return {
      tooltip: { trigger: "axis" },
      legend: { bottom: 0 },
      grid: { left: 60, right: 60, top: 24, bottom: 48 },
      xAxis: { type: "category", data: years.map((y) => y.period_label) },
      yAxis: [
        { type: "value", name: "Production (Mt)", position: "left" },
        { type: "value", name: "Yield (t/ha)", position: "right", min: 3.5 },
      ],
      series: [
        {
          name: "Milled Production (Mt)",
          type: "bar",
          yAxisIndex: 0,
          itemStyle: { color: "#0ea5e9" },
          data: years.map((y) => Number((y.national_production_mt / 1_000_000).toFixed(2))),
        },
        {
          name: "Weighted Yield (t/ha)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          itemStyle: { color: "#047857" },
          data: years.map((y) => y.national_weighted_yield_t_ha),
        },
      ],
    };
  }, [years]);

  const sensitivityOption: echarts.EChartsCoreOption = useMemo(() => {
    const params = sensData?.parameters ?? [];
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      grid: { left: 210, right: 32, top: 16, bottom: 32 },
      xAxis: { type: "value", name: "Variance Share (%)", max: 100 },
      yAxis: {
        type: "category",
        data: params.map((p) => p.label),
        inverse: true,
      },
      series: [
        {
          name: "Rank-Correlation Variance Share (%)",
          type: "bar",
          itemStyle: { color: "#7c3aed" },
          data: params.map((p) => p.variance_share_pct),
        },
      ],
    };
  }, [sensData]);

  const activeYear = years[yearIdx] ?? null;

  const tabs: { id: TabId; label: string; tag: string }[] = [
    { id: "alerts", label: "Early-Warning Alerts", tag: "DSS-06" },
    { id: "explain", label: "Explainable Drivers", tag: "DSS-04" },
    { id: "timeline", label: "Multi-Year Timeline", tag: "GEO-14" },
    { id: "optimize", label: "LP Resource Optimizer", tag: "SIM-08" },
    { id: "sensitivity", label: "Ensemble Sensitivity", tag: "SIM-09" },
  ];

  return (
    <div className="space-y-6">
      <div
        role="tablist"
        aria-label="Advanced analytics workspaces"
        className="flex flex-wrap gap-2 border-b border-slate-200 pb-3"
      >
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              tab === t.id
                ? "bg-brand-700 text-white shadow-sm"
                : "bg-slate-100 text-slate-700 hover:bg-slate-200"
            }`}
          >
            {t.label}{" "}
            <span className="ml-1 rounded bg-black/15 px-1 py-0.5 font-mono text-[10px]">
              {t.tag}
            </span>
          </button>
        ))}
      </div>

      {tab === "alerts" && (
        <div className="space-y-4">
          {initialAlerts ? (
            <>
              <div className="grid gap-3 sm:grid-cols-4">
                <Card title="Total Active Alerts">
                  <div className="text-2xl font-bold tabular-nums">{initialAlerts.total_alerts}</div>
                </Card>
                <Card title="Critical">
                  <div className="text-2xl font-bold text-red-700 tabular-nums">
                    {initialAlerts.critical_count}
                  </div>
                </Card>
                <Card title="Warning">
                  <div className="text-2xl font-bold text-amber-700 tabular-nums">
                    {initialAlerts.warning_count}
                  </div>
                </Card>
                <Card title="Unmonitored Blocked Gaps">
                  <div className="text-2xl font-bold text-slate-700 tabular-nums">
                    {initialAlerts.unmonitored_domains.length}
                  </div>
                </Card>
              </div>

              <div className="flex flex-wrap gap-3 text-sm">
                <label className="flex items-center gap-2">
                  <span className="text-xs font-medium text-slate-600">Category</span>
                  <select
                    value={alertCategory}
                    onChange={(e) => setAlertCategory(e.target.value)}
                    className="rounded border border-slate-300 px-2 py-1 text-xs"
                  >
                    <option value="all">All categories</option>
                    <option value="drought">Drought (SPEI-3)</option>
                    <option value="heat_stress">Heat stress</option>
                    <option value="flood_exposure">Flood exposure</option>
                    <option value="price_surge">Price surge</option>
                    <option value="model_drift">Model drift</option>
                  </select>
                </label>
                <label className="flex items-center gap-2">
                  <span className="text-xs font-medium text-slate-600">Severity</span>
                  <select
                    value={alertSeverity}
                    onChange={(e) => setAlertSeverity(e.target.value)}
                    className="rounded border border-slate-300 px-2 py-1 text-xs"
                  >
                    <option value="all">All severities</option>
                    <option value="critical">Critical</option>
                    <option value="warning">Warning</option>
                  </select>
                </label>
              </div>

              <Card title="Rule-Based Threshold Alerts" badge={<StatusBadge tone="warn">Analytical only</StatusBadge>}>
                <p className="mb-3 text-xs text-slate-600">{initialAlerts.disclaimer}</p>
                {filteredAlerts.length === 0 ? (
                  <p className="text-sm text-slate-600">No alerts match the selected filter.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="uppercase text-slate-600">
                        <tr>
                          <th className="py-1.5 pr-3">Severity</th>
                          <th className="py-1.5 pr-3">Category</th>
                          <th className="py-1.5 pr-3">District / Scope</th>
                          <th className="py-1.5 pr-3">Observed vs Threshold</th>
                          <th className="py-1.5">Summary</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredAlerts.slice(0, 35).map((a) => (
                          <tr key={a.alert_id} className="border-t border-slate-100">
                            <td className="py-1.5 pr-3">
                              <StatusBadge tone={severityTone(a.severity)}>{a.severity}</StatusBadge>
                            </td>
                            <td className="py-1.5 pr-3 font-mono">{a.category}</td>
                            <td className="py-1.5 pr-3 font-medium">
                              {a.admin_name_en} ({a.period_label})
                            </td>
                            <td className="py-1.5 pr-3 tabular-nums">
                              {a.observed_value} / {a.threshold_value} {a.unit}
                            </td>
                            <td className="py-1.5 text-slate-700">{a.summary}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>

              <Card title="Explicitly Unmonitored Institutional Gaps">
                <ul className="list-disc space-y-1 pl-5 text-xs text-slate-700">
                  {initialAlerts.unmonitored_domains.map((u) => (
                    <li key={u}>{u}</li>
                  ))}
                </ul>
              </Card>
            </>
          ) : (
            <p className="text-sm text-slate-600">Alerts data unavailable.</p>
          )}
        </div>
      )}

      {tab === "explain" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-sm">
              <span className="font-medium text-slate-700">District (Boro rice):</span>
              <select
                value={explainCode}
                onChange={(e) => void refreshExplain(e.target.value)}
                className="rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              >
                {districts.map((d) => (
                  <option key={d.code} value={d.code}>
                    {d.name_en} ({d.code})
                  </option>
                ))}
              </select>
            </label>
            {explainLoading && <span className="text-xs text-slate-500">Computing...</span>}
          </div>

          {explainData ? (
            <>
              <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                <strong>Non-Causal Caveat (SCI-05 / DSS-04):</strong>{" "}
                {explainData.caveats.join(" ")}
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <Card title={`Observed Yield (${explainData.period_label})`}>
                  <div className="text-xl font-bold tabular-nums">
                    {explainData.observed_yield_t_ha ?? "NULL"} t/ha
                  </div>
                </Card>
                <Card title="National Benchmark">
                  <div className="text-xl font-bold tabular-nums">
                    {explainData.benchmark_yield_t_ha} t/ha
                  </div>
                </Card>
                <Card title="Unexplained Residual">
                  <div className="text-xl font-bold tabular-nums">
                    {explainData.residual_unexplained_t_ha ?? "—"} t/ha
                  </div>
                </Card>
              </div>

              <ProvenanceChart
                title={`Additive Yield Driver Attribution — ${explainData.admin_name_en}`}
                subtitle={`Boro rice (${explainData.period_label}) relative to national mean`}
                unit="t/ha"
                natures={["estimated"]}
                citation="BRRI/BBS rice observations + NASA POWER + ISRIC SoilGrids 2.0 (associative decomposition, non-causal)"
                note="SRDI coastal salinity & BWDB groundwater remain omitted and appear in the unexplained residual."
                option={explainOption}
              />
            </>
          ) : (
            <p className="text-sm text-slate-600">Select a district to inspect driver attributions.</p>
          )}
        </div>
      )}

      {tab === "timeline" && (
        <div className="space-y-4">
          {years.length > 0 && activeYear ? (
            <>
              <Card
                title={`Multi-Year National & District Playback (${activeYear.period_label})`}
                badge={<DataNatureBadge nature="observed" />}
              >
                <div className="flex flex-wrap items-center gap-4">
                  <button
                    type="button"
                    onClick={() => setPlaying((p) => !p)}
                    className="rounded bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800"
                  >
                    {playing ? "Pause" : "Play Timeline"}
                  </button>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(0, years.length - 1)}
                    value={yearIdx}
                    onChange={(e) => {
                      setPlaying(false);
                      setYearIdx(Number(e.target.value));
                    }}
                    aria-label="Crop year timeline slider"
                    className="w-64 flex-1"
                  />
                  <span className="font-mono text-sm font-semibold">{activeYear.period_label}</span>
                </div>
                <div className="mt-4 grid gap-3 sm:grid-cols-4 text-sm">
                  <div className="rounded border border-slate-200 p-2.5">
                    <div className="text-xs text-slate-500">National Production</div>
                    <div className="text-lg font-bold tabular-nums">
                      {(activeYear.national_production_mt / 1_000_000).toFixed(2)} Mt
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 p-2.5">
                    <div className="text-xs text-slate-500">Harvested Area</div>
                    <div className="text-lg font-bold tabular-nums">
                      {(activeYear.national_area_ha / 1_000_000).toFixed(2)} M ha
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 p-2.5">
                    <div className="text-xs text-slate-500">Weighted Yield</div>
                    <div className="text-lg font-bold tabular-nums">
                      {activeYear.national_weighted_yield_t_ha ?? "—"} t/ha
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 p-2.5">
                    <div className="text-xs text-slate-500">Est. Irrigation Vol.</div>
                    <div className="text-lg font-bold tabular-nums">
                      {activeYear.national_irrigation_mcm
                        ? `${(activeYear.national_irrigation_mcm / 1000).toFixed(2)} km³`
                        : "—"}
                    </div>
                  </div>
                </div>
              </Card>

              <ProvenanceChart
                title="National Boro Rice Production & Yield Trajectory (2012-13 to 2023-24)"
                unit="Mt & t/ha"
                natures={["observed"]}
                citation="BRRI / BBS 64-District Rice Statistics (2012-13 to 2023-24)"
                option={timelineOption}
              />

              <Card title={`Top Producing Districts in ${activeYear.period_label}`}>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="uppercase text-slate-600">
                      <tr>
                        <th className="py-1.5 pr-3">District</th>
                        <th className="py-1.5 pr-3">Production (t)</th>
                        <th className="py-1.5 pr-3">Area (ha)</th>
                        <th className="py-1.5 pr-3">Yield (t/ha)</th>
                        <th className="py-1.5">Est. Irrigation (Mm³)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {activeYear.top_districts.slice(0, 12).map((d) => (
                        <tr key={d.admin_code} className="border-t border-slate-100">
                          <td className="py-1.5 pr-3 font-medium">{d.admin_name_en}</td>
                          <td className="py-1.5 pr-3 tabular-nums">
                            {d.production_mt?.toLocaleString() ?? "—"}
                          </td>
                          <td className="py-1.5 pr-3 tabular-nums">
                            {d.area_ha?.toLocaleString() ?? "—"}
                          </td>
                          <td className="py-1.5 pr-3 tabular-nums">{d.yield_t_ha ?? "—"}</td>
                          <td className="py-1.5 tabular-nums">
                            {d.irrigation_volume_mcm?.toLocaleString() ?? "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </>
          ) : (
            <p className="text-sm text-slate-600">Timeline series unavailable.</p>
          )}
        </div>
      )}

      {tab === "optimize" && (
        <div className="space-y-4">
          <Card title="Bounded LP Water & Fertilizer Subsidy Optimizer (SIM-08)" badge={<DataNatureBadge nature="scenario" />}>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 text-xs">
              <label className="space-y-1">
                <span className="font-semibold">Water Budget ({waterBudgetPct}% of baseline)</span>
                <input
                  type="range"
                  min={75}
                  max={105}
                  value={waterBudgetPct}
                  onChange={(e) => setWaterBudgetPct(Number(e.target.value))}
                  className="w-full"
                />
              </label>
              <label className="space-y-1">
                <span className="font-semibold">Min District Equity Floor ({equityFloorPct}%)</span>
                <input
                  type="range"
                  min={65}
                  max={Math.min(95, waterBudgetPct)}
                  value={Math.min(equityFloorPct, waterBudgetPct)}
                  onChange={(e) => setEquityFloorPct(Number(e.target.value))}
                  className="w-full"
                />
              </label>
              <label className="space-y-1">
                <span className="font-semibold">Subsidy Budget (10⁶ BDT)</span>
                <input
                  type="number"
                  min={0}
                  max={100000}
                  step={500}
                  value={subsidyBudget}
                  onChange={(e) => setSubsidyBudget(Number(e.target.value))}
                  className="w-full rounded border border-slate-300 px-2 py-1"
                />
              </label>
              <label className="space-y-1">
                <span className="font-semibold">Objective</span>
                <select
                  value={objective}
                  onChange={(e) =>
                    setObjective(
                      e.target.value as "production" | "water_productivity" | "farm_income",
                    )
                  }
                  className="w-full rounded border border-slate-300 px-2 py-1"
                >
                  <option value="production">Maximize Rice Production</option>
                  <option value="water_productivity">Maximize Water Productivity</option>
                  <option value="farm_income">Maximize Farm Income</option>
                </select>
              </label>
            </div>
            <button
              type="button"
              onClick={() => void runOptimizer()}
              disabled={optLoading}
              className="mt-4 rounded bg-brand-700 px-4 py-1.5 text-xs font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
            >
              {optLoading ? "Solving LP..." : "Solve Optimal Allocation"}
            </button>
          </Card>

          {optData && (
            <>
              <div className="grid gap-3 sm:grid-cols-4">
                <Card title="Water Saved">
                  <div className="text-xl font-bold text-sky-700 tabular-nums">
                    {optData.water_saved_mm3.toLocaleString()} Mm³
                  </div>
                </Card>
                <Card title="Production Delta">
                  <div className="text-xl font-bold tabular-nums">
                    {optData.production_delta_pct >= 0 ? "+" : ""}
                    {optData.production_delta_pct}%
                  </div>
                  <div className="text-xs text-slate-500 tabular-nums">
                    {optData.production_delta_t.toLocaleString()} t
                  </div>
                </Card>
                <Card title="Marginal Shadow Price">
                  <div className="text-xl font-bold tabular-nums">
                    {optData.shadow_price_t_per_mm3} t/Mm³
                  </div>
                </Card>
                <Card title="Districts Optimized">
                  <div className="text-xl font-bold tabular-nums">{optData.districts_count}</div>
                </Card>
              </div>

              <Card title="Top District Allocations (Hypothetical LP Solution)">
                <p className="mb-2 text-xs text-amber-800">{optData.assumptions.join(" ")}</p>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="uppercase text-slate-600">
                      <tr>
                        <th className="py-1.5 pr-3">District</th>
                        <th className="py-1.5 pr-3">Baseline Water (Mm³)</th>
                        <th className="py-1.5 pr-3">Allocated (Mm³)</th>
                        <th className="py-1.5 pr-3">Delta (%)</th>
                        <th className="py-1.5 pr-3">Marginal Return (t/Mm³)</th>
                        <th className="py-1.5">Subsidy Share (M BDT)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {optData.allocations.slice(0, 15).map((r) => (
                        <tr key={r.admin_code} className="border-t border-slate-100">
                          <td className="py-1.5 pr-3 font-medium">{r.admin_name_en}</td>
                          <td className="py-1.5 pr-3 tabular-nums">{r.baseline_water_mm3}</td>
                          <td className="py-1.5 pr-3 tabular-nums">{r.allocated_water_mm3}</td>
                          <td className="py-1.5 pr-3 tabular-nums">
                            {r.water_delta_pct >= 0 ? "+" : ""}
                            {r.water_delta_pct}%
                          </td>
                          <td className="py-1.5 pr-3 tabular-nums">{r.marginal_return_t_per_mm3}</td>
                          <td className="py-1.5 tabular-nums">{r.allocated_subsidy_m_bdt}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </>
          )}
        </div>
      )}

      {tab === "sensitivity" && (
        <div className="space-y-4">
          <Card title="Seeded Latin-Hypercube Ensemble Sensitivity (SIM-09)" badge={<DataNatureBadge nature="scenario" />}>
            <div className="flex flex-wrap items-end gap-4 text-xs">
              <label className="space-y-1">
                <span className="block font-semibold">Ensemble Members (20–300)</span>
                <input
                  type="number"
                  min={20}
                  max={300}
                  step={20}
                  value={sensSamples}
                  onChange={(e) => setSensSamples(Number(e.target.value))}
                  className="w-28 rounded border border-slate-300 px-2 py-1"
                />
              </label>
              <label className="space-y-1">
                <span className="block font-semibold">Deterministic Seed</span>
                <input
                  type="number"
                  min={1}
                  value={sensSeed}
                  onChange={(e) => setSensSeed(Number(e.target.value))}
                  className="w-32 rounded border border-slate-300 px-2 py-1"
                />
              </label>
              <button
                type="button"
                onClick={() => void runSensitivity()}
                disabled={sensLoading}
                className="rounded bg-brand-700 px-4 py-1.5 text-xs font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
              >
                {sensLoading ? "Running Ensemble..." : "Run Ensemble Sweep"}
              </button>
            </div>
          </Card>

          {sensError && (
            <p role="alert" className="rounded border border-red-300 bg-red-50 p-2.5 text-sm text-red-900">
              {sensError}
            </p>
          )}

          {sensData && (
            <>
              <ProvenanceChart
                title={`Global Sensitivity Ranking — ${sensData.scope_name_en} (${sensData.n_samples} LHS draws, seed ${sensData.seed})`}
                unit="% variance share"
                natures={["scenario"]}
                citation="bdtwin 10-stage FAO-33 simulator (Latin-Hypercube rank-correlation sensitivity; non-causal)"
                note={sensData.methodology_note}
                option={sensitivityOption}
              />

              <Card title="Ensemble Outcome Percentiles (p05 – p95)">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="uppercase text-slate-600">
                      <tr>
                        <th className="py-1.5 pr-3">Metric</th>
                        <th className="py-1.5 pr-3">Unit</th>
                        <th className="py-1.5 pr-3">Baseline</th>
                        <th className="py-1.5 pr-3">p05</th>
                        <th className="py-1.5 pr-3">p50 (Median)</th>
                        <th className="py-1.5">p95</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sensData.quantiles.map((q) => (
                        <tr key={q.metric_code} className="border-t border-slate-100">
                          <td className="py-1.5 pr-3 font-medium">{q.metric_label}</td>
                          <td className="py-1.5 pr-3 font-mono">{q.unit}</td>
                          <td className="py-1.5 pr-3 tabular-nums">{q.baseline.toLocaleString()}</td>
                          <td className="py-1.5 pr-3 tabular-nums">{q.p05.toLocaleString()}</td>
                          <td className="py-1.5 pr-3 font-semibold tabular-nums">
                            {q.p50.toLocaleString()}
                          </td>
                          <td className="py-1.5 tabular-nums">{q.p95.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </>
          )}
        </div>
      )}
    </div>
  );
}
