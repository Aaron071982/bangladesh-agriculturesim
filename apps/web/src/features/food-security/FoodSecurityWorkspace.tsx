"use client";

import { useEffect, useMemo, useState } from "react";
import type * as echarts from "echarts";

import { ProvenanceChart } from "@/components/charts/EChart";
import { DataNatureBadge } from "@/components/ui/Badges";
import { Card } from "@/components/ui/Panel";
import { browserGet } from "@/lib/api/browser";
import {
  foodBalanceRowSchema,
  pageEnvelope,
  type FoodBalanceRow,
  type FoodBalanceSummary,
} from "@/lib/api/schemas";

const EMPTY_FBS: FoodBalanceRow[] = [];

const RISK_STYLE: Record<string, string> = {
  low: "bg-emerald-50 text-emerald-900 ring-emerald-300",
  moderate: "bg-amber-50 text-amber-900 ring-amber-300",
  high_import_dependency: "bg-red-50 text-red-900 ring-red-300",
};

interface Props {
  summary: FoodBalanceSummary;
}

export function FoodSecurityWorkspace({ summary }: Props) {
  const [selectedItem, setSelectedItem] = useState<string>(
    summary.items.find((i) => i.item_code === "rice_products")?.item_code ??
      summary.items[0]?.item_code ??
      "rice_products",
  );

  const [state, setState] = useState<{ item: string; rows: FoodBalanceRow[] }>({
    item: "",
    rows: EMPTY_FBS,
  });

  useEffect(() => {
    let cancelled = false;
    void browserGet(
      `/food-balance?item_code=${encodeURIComponent(selectedItem)}&limit=100`,
      pageEnvelope(foodBalanceRowSchema),
    ).then((res) => {
      if (cancelled) return;
      setState({ item: selectedItem, rows: res.ok ? res.data.data : EMPTY_FBS });
    });
    return () => {
      cancelled = true;
    };
  }, [selectedItem]);

  const rows = state.item === selectedItem ? state.rows : EMPTY_FBS;
  const loading = state.item !== selectedItem;

  const rice = summary.items.find((i) => i.item_code === "rice_products");
  const wheat = summary.items.find((i) => i.item_code === "wheat_products");
  const cereals = summary.items.find((i) => i.item_code === "cereals_total");
  const currentMeta = summary.items.find((i) => i.item_code === selectedItem);

  const supplyOption = useMemo<echarts.EChartsCoreOption>(() => {
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 62, right: 20, top: 36, bottom: 32 },
      xAxis: { type: "category", data: rows.map((r) => String(r.year)) },
      yAxis: { type: "value", name: "1,000 tonnes" },
      series: [
        {
          name: "Domestic production",
          type: "bar",
          data: rows.map((r) => r.production_kt),
          itemStyle: { color: "#0f766e" },
        },
        {
          name: "Imports",
          type: "bar",
          data: rows.map((r) => r.import_kt),
          itemStyle: { color: "#d97706" },
        },
        {
          name: "Domestic supply",
          type: "line",
          data: rows.map((r) => r.domestic_supply_kt),
          lineStyle: { width: 2.2, color: "#0f172a" },
          itemStyle: { color: "#0f172a" },
        },
      ],
    };
  }, [rows]);

  const ratioOption = useMemo<echarts.EChartsCoreOption>(() => {
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 54, right: 54, top: 36, bottom: 32 },
      xAxis: { type: "category", data: rows.map((r) => String(r.year)) },
      yAxis: [
        { type: "value", name: "Ratio (%)", min: 0, max: 110 },
        { type: "value", name: "kcal/cap/d", scale: true },
      ],
      series: [
        {
          name: "Self-sufficiency (SSR %)",
          type: "line",
          yAxisIndex: 0,
          data: rows.map((r) => r.self_sufficiency_pct),
          lineStyle: { width: 2.2, color: "#059669" },
          itemStyle: { color: "#059669" },
        },
        {
          name: "Import dependency (IDR %)",
          type: "line",
          yAxisIndex: 0,
          data: rows.map((r) => r.import_dependency_pct),
          lineStyle: { width: 2.2, color: "#dc2626" },
          itemStyle: { color: "#dc2626" },
        },
        {
          name: "Caloric supply (kcal/cap/d)",
          type: "line",
          yAxisIndex: 1,
          data: rows.map((r) => r.food_supply_kcal_capita_day),
          lineStyle: { width: 2, type: "dashed", color: "#2563eb" },
          itemStyle: { color: "#2563eb" },
        },
      ],
    };
  }, [rows]);

  return (
    <div className="space-y-6" data-testid="food-security-workspace">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card title="Rice production (paddy eq.)" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {rice?.production_kt != null ? (rice.production_kt / 1000).toFixed(2) : "—"}{" "}
            <span className="text-xs font-normal text-slate-600">M tonnes</span>
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Year: <strong>{rice?.latest_year ?? summary.latest_year ?? "—"}</strong> · SSR:{" "}
            <strong>{rice?.self_sufficiency_pct?.toFixed(1) ?? "—"}%</strong>
          </p>
        </Card>

        <Card title="Rice caloric share" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {rice?.food_supply_kcal_capita_day?.toFixed(0) ?? "—"}{" "}
            <span className="text-xs font-normal text-slate-600">kcal/cap/day</span>
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Per-capita food supply:{" "}
            <strong>{rice?.food_supply_kg_capita_yr?.toFixed(1) ?? "—"} kg/yr</strong>
          </p>
        </Card>

        <Card title="Wheat import dependency" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-red-700">
            {wheat?.import_dependency_pct?.toFixed(1) ?? "—"}%
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Imports: <strong>{wheat?.import_kt?.toLocaleString() ?? "—"}k t</strong> vs Prod:{" "}
            <strong>{wheat?.production_kt?.toLocaleString() ?? "—"}k t</strong>
          </p>
        </Card>

        <Card title="Total cereals SSR" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {cereals?.self_sufficiency_pct?.toFixed(1) ?? "—"}%
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Domestic supply:{" "}
            <strong>
              {cereals?.domestic_supply_kt != null
                ? `${(cereals.domestic_supply_kt / 1000).toFixed(2)} M t`
                : "—"}
            </strong>
          </p>
        </Card>
      </div>

      {summary.notes.length > 0 && (
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-800">
          <p className="font-semibold text-slate-900">Accounting conventions (FAOSTAT FBS)</p>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {summary.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </div>
      )}

      {summary.items.length > 0 && (
        <>
          <div className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
            <label htmlFor="fbs-item" className="block text-xs font-semibold text-slate-700">
              Select staple food balance group
            </label>
            <select
              id="fbs-item"
              value={selectedItem}
              onChange={(e) => setSelectedItem(e.target.value)}
              className="mt-1 w-full max-w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900 sm:w-auto"
            >
              {summary.items.map((it) => (
                <option key={it.item_code} value={it.item_code}>
                  {it.item_name} (SSR {it.self_sufficiency_pct?.toFixed(1) ?? "—"}%)
                </option>
              ))}
            </select>

            <div className="mt-4 grid gap-6 xl:grid-cols-2">
              {loading ? (
                <p className="py-8 text-center text-sm text-slate-600">Loading balance history…</p>
              ) : (
                <>
                  <ProvenanceChart
                    testId="fbs-supply-chart"
                    title={`Production, Imports & Domestic Supply — ${currentMeta?.item_name ?? selectedItem}`}
                    subtitle="National annual FAOSTAT food balance (2010–2024)"
                    unit="1,000 tonnes"
                    natures={["observed"]}
                    citation={summary.citation ?? "FAOSTAT Food Balance Sheets (CC BY-IGO 3.0)"}
                    option={supplyOption}
                  />
                  <ProvenanceChart
                    testId="fbs-ratio-chart"
                    title={`Self-Sufficiency, Import Dependency & Calories — ${currentMeta?.item_name ?? selectedItem}`}
                    subtitle="Structural food-security risk indicators (FOOD-03)"
                    unit="% & kcal/cap/d"
                    natures={["observed"]}
                    citation={summary.citation ?? "FAOSTAT Food Balance Sheets (CC BY-IGO 3.0)"}
                    option={ratioOption}
                  />
                </>
              )}
            </div>
          </div>

          <section className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">
              Latest national staple balance table ({summary.latest_year})
            </h2>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead>
                  <tr className="bg-slate-50 text-left font-semibold text-slate-700">
                    <th className="px-3 py-2">Commodity group</th>
                    <th className="px-3 py-2 text-right">Production (kt)</th>
                    <th className="px-3 py-2 text-right">Imports (kt)</th>
                    <th className="px-3 py-2 text-right">Supply (kt)</th>
                    <th className="px-3 py-2 text-right">kg/cap/yr</th>
                    <th className="px-3 py-2 text-right">kcal/cap/d</th>
                    <th className="px-3 py-2 text-right">SSR %</th>
                    <th className="px-3 py-2 text-right">IDR %</th>
                    <th className="px-3 py-2">Risk flag</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {summary.items.map((it) => (
                    <tr key={it.item_code} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-medium text-slate-900">{it.item_name}</td>
                      <td className="px-3 py-2 text-right font-mono">
                        {it.production_kt?.toLocaleString() ?? "NULL"}
                      </td>
                      <td className="px-3 py-2 text-right font-mono">
                        {it.import_kt?.toLocaleString() ?? "NULL"}
                      </td>
                      <td className="px-3 py-2 text-right font-mono">
                        {it.domestic_supply_kt?.toLocaleString() ?? "NULL"}
                      </td>
                      <td className="px-3 py-2 text-right font-mono">
                        {it.food_supply_kg_capita_yr?.toFixed(1) ?? "NULL"}
                      </td>
                      <td className="px-3 py-2 text-right font-mono">
                        {it.food_supply_kcal_capita_day?.toFixed(0) ?? "NULL"}
                      </td>
                      <td className="px-3 py-2 text-right font-mono">
                        {it.self_sufficiency_pct?.toFixed(1) ?? "NULL"}%
                      </td>
                      <td className="px-3 py-2 text-right font-mono">
                        {it.import_dependency_pct?.toFixed(1) ?? "NULL"}%
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${
                            RISK_STYLE[it.risk_flag] ?? RISK_STYLE.low
                          }`}
                        >
                          {it.risk_flag.replaceAll("_", " ")}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
