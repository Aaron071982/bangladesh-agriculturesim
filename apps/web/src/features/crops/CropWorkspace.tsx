"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import type * as echarts from "echarts";

import { ProvenanceChart } from "@/components/charts/EChart";
import { DataNatureBadge, StatusBadge } from "@/components/ui/Badges";
import { EmptyNotice } from "@/components/ui/Panel";
import { browserGet } from "@/lib/api/browser";
import {
  climateMonthSchema,
  cropObservationSchema,
  envelope,
  forecastPointSchema,
  pageEnvelope,
  type AdminUnit,
  type ClimateMonth,
  type Crop,
  type CropObservation,
  type CropSummary,
  type ForecastPoint,
  type ModelVersion,
} from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

type MetricKey = "yield_t_ha" | "production_mt" | "area_ha";

const METRIC_META: Record<MetricKey, { label: string; unit: string }> = {
  yield_t_ha: { label: "Milled rice yield", unit: "t/ha" },
  production_mt: { label: "Milled rice production", unit: "t" },
  area_ha: { label: "Harvested area", unit: "ha" },
};

const CROP_COLORS: Record<string, string> = {
  rice_boro: "#006a4e",
  rice_aman: "#0284c7",
  rice_aus: "#d97706",
};

function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "NULL";
  return v.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function readMetric(obj: Record<string, unknown>, path: string[]): number | null {
  let cur: unknown = obj;
  for (const key of path) {
    if (!cur || typeof cur !== "object") return null;
    cur = (cur as Record<string, unknown>)[key];
  }
  return typeof cur === "number" ? cur : null;
}

export function CropWorkspace({
  crops,
  summary,
  models,
  districts,
}: {
  crops: Crop[];
  summary: CropSummary | null;
  models: ModelVersion[];
  districts: AdminUnit[];
}) {
  const { locale, t, formatPlaceName } = useLocale();
  const searchParams = useSearchParams();
  const initialUnit = searchParams?.get("unit") ?? "BD5064";
  const validInitial = districts.some((d) => d.code === initialUnit)
    ? initialUnit
    : (summary?.pilot_districts[0]?.code ?? "NATIONAL");

  const [selectedDistrict, setSelectedDistrict] = useState<string>(validInitial);
  const [selectedCrop, setSelectedCrop] = useState<string>(
    crops.find((c) => c.is_pilot)?.code ?? crops[0]?.code ?? "rice_boro",
  );
  const [metric, setMetric] = useState<MetricKey>("yield_t_ha");

  const yieldModels = useMemo(
    () => models.filter((m) => m.target_variable === "yield_t_ha"),
    [models],
  );
  const areaModels = useMemo(() => models.filter((m) => m.target_variable === "area_ha"), [models]);

  const defaultYieldModel =
    yieldModels.find((m) => m.beats_baselines)?.slug ?? yieldModels[0]?.slug ?? "";
  const [selectedModelSlug, setSelectedModelSlug] = useState<string>(defaultYieldModel);
  const [activeCardSlug, setActiveCardSlug] = useState<string>(defaultYieldModel);

  const [loadedData, setLoadedData] = useState<{
    code: string;
    obs: CropObservation[];
    climate: ClimateMonth[];
    forecasts: ForecastPoint[];
  }>({ code: "", obs: [], climate: [], forecasts: [] });

  useEffect(() => {
    if (selectedDistrict === "NATIONAL") return;
    let cancelled = false;
    void Promise.all([
      browserGet(
        `/crops/observations?admin_code=${encodeURIComponent(selectedDistrict)}&limit=500`,
        pageEnvelope(cropObservationSchema),
      ),
      browserGet(
        `/climate/observations?admin_code=${encodeURIComponent(selectedDistrict)}&start_year=2018&end_year=2025`,
        envelope(climateMonthSchema.array()),
      ),
      browserGet(
        `/forecasts?admin_code=${encodeURIComponent(selectedDistrict)}&limit=500`,
        pageEnvelope(forecastPointSchema),
      ),
    ]).then(([obsRes, climRes, fcRes]) => {
      if (cancelled) return;
      setLoadedData({
        code: selectedDistrict,
        obs: obsRes.ok ? obsRes.data.data : [],
        climate: climRes.ok ? climRes.data.data : [],
        forecasts: fcRes.ok ? fcRes.data.data : [],
      });
    });
    return () => {
      cancelled = true;
    };
  }, [selectedDistrict]);

  const loadingDistrict = selectedDistrict !== "NATIONAL" && loadedData.code !== selectedDistrict;
  const districtObs = useMemo(
    () => (loadedData.code === selectedDistrict ? loadedData.obs : []),
    [loadedData, selectedDistrict],
  );
  const climateMonths = useMemo(
    () => (loadedData.code === selectedDistrict ? loadedData.climate : []),
    [loadedData, selectedDistrict],
  );
  const districtForecasts = useMemo(
    () => (loadedData.code === selectedDistrict ? loadedData.forecasts : []),
    [loadedData, selectedDistrict],
  );

  const selectedDistrictObj = useMemo(
    () => districts.find((d) => d.code === selectedDistrict) ?? null,
    [districts, selectedDistrict],
  );

  const districtDisplay = selectedDistrictObj
    ? formatPlaceName(selectedDistrictObj.name_en, selectedDistrictObj.name_bn)
    : { label: t("nationalAll"), isFallback: false };

  // 1. Historical Rice Trend ECharts option (National OR selected district).
  const historicalOption = useMemo<echarts.EChartsCoreOption>(() => {
    const unit = METRIC_META[metric].unit;
    if (selectedDistrict === "NATIONAL") {
      const annual = summary?.annual_series ?? [];
      const periods = Array.from(new Set(annual.map((r) => r.period_label)));
      const series = crops.map((crop) => {
        const byPeriod = new Map(
          annual.filter((r) => r.crop_code === crop.code).map((r) => [r.period_label, r]),
        );
        return {
          name: locale === "bn" && crop.name_bn ? crop.name_bn : crop.name_en,
          type: "line",
          smooth: false,
          symbolSize: 6,
          itemStyle: { color: CROP_COLORS[crop.code] ?? "#334155" },
          data: periods.map((p) => {
            const row = byPeriod.get(p);
            if (!row) return null;
            if (metric === "yield_t_ha") return row.weighted_yield_t_ha;
            if (metric === "production_mt") return row.total_production_mt;
            return row.total_area_ha;
          }),
        };
      });
      return {
        tooltip: {
          trigger: "axis",
          valueFormatter: (v: unknown) =>
            typeof v === "number" ? `${fmtNum(v, metric === "yield_t_ha" ? 3 : 0)} ${unit}` : "NULL",
        },
        legend: { top: 0 },
        grid: { left: 68, right: 20, top: 36, bottom: 32 },
        xAxis: { type: "category", data: periods },
        yAxis: { type: "value", name: unit, scale: metric === "yield_t_ha" },
        series,
      };
    }

    const filtered = districtObs.filter((o) => o.variable_code === metric);
    const periods = Array.from(new Set(filtered.map((o) => o.period_label)));
    const series = crops.map((crop) => {
      const byPeriod = new Map(
        filtered.filter((o) => o.crop_code === crop.code).map((o) => [o.period_label, o]),
      );
      return {
        name: locale === "bn" && crop.name_bn ? crop.name_bn : crop.name_en,
        type: "line",
        smooth: false,
        connectNulls: false,
        symbolSize: 7,
        itemStyle: { color: CROP_COLORS[crop.code] ?? "#334155" },
        data: periods.map((p) => {
          const rec = byPeriod.get(p);
          if (!rec || rec.value === null) return null;
          return {
            value: rec.value,
            itemStyle:
              rec.quality_flag !== "ok"
                ? { color: "#d97706", borderColor: "#78350f", borderWidth: 2 }
                : undefined,
          };
        }),
      };
    });
    return {
      tooltip: {
        trigger: "axis",
        valueFormatter: (v: unknown) =>
          typeof v === "number" ? `${fmtNum(v, metric === "yield_t_ha" ? 3 : 0)} ${unit}` : "NULL",
      },
      legend: { top: 0 },
      grid: { left: 68, right: 20, top: 36, bottom: 32 },
      xAxis: { type: "category", data: periods },
      yAxis: { type: "value", name: unit, scale: metric === "yield_t_ha" },
      series,
    };
  }, [crops, districtObs, locale, metric, selectedDistrict, summary]);

  const flaggedNotes = useMemo(() => {
    if (selectedDistrict === "NATIONAL") return [];
    return districtObs.filter(
      (o) =>
        o.crop_code === selectedCrop &&
        o.variable_code === metric &&
        o.quality_flag !== "ok" &&
        o.quality_notes,
    );
  }, [districtObs, metric, selectedCrop, selectedDistrict]);

  // 2. Boro Yield Backtest & Forecast ECharts option (with 80% & 95% uncertainty bands).
  const yieldForecastOption = useMemo<echarts.EChartsCoreOption>(() => {
    const pts = districtForecasts
      .filter((f) => f.model_slug === selectedModelSlug && f.variable_code === "yield_t_ha")
      .sort((a, b) => a.period_start.localeCompare(b.period_start));
    const periods = pts.map((p) => p.period_label);
    const band95Base = pts.map((p) => p.lower_95);
    const band95Span = pts.map((p) => Number((p.upper_95 - p.lower_95).toFixed(4)));
    const band80Base = pts.map((p) => p.lower_80);
    const band80Span = pts.map((p) => Number((p.upper_80 - p.lower_80).toFixed(4)));
    return {
      tooltip: {
        trigger: "axis",
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [];
          const idx = typeof list[0]?.dataIndex === "number" ? list[0].dataIndex : -1;
          const p = pts[idx];
          if (!p) return "";
          return [
            `<strong>${p.period_label}</strong> (${p.is_backtest ? "Out-of-sample backtest" : "Forward forecast"})`,
            p.actual_value !== null ? `Observed: <b>${p.actual_value.toFixed(3)} t/ha</b>` : "Observed: not yet reported",
            `Point forecast: <b>${p.point_estimate.toFixed(3)} t/ha</b>`,
            `80% interval: ${p.lower_80.toFixed(3)} to ${p.upper_80.toFixed(3)} t/ha`,
            `95% interval: ${p.lower_95.toFixed(3)} to ${p.upper_95.toFixed(3)} t/ha`,
          ].join("<br/>");
        },
      },
      legend: { top: 0, data: ["Observed actual", "Forecast point", "80% interval", "95% interval"] },
      grid: { left: 56, right: 20, top: 36, bottom: 32 },
      xAxis: { type: "category", data: periods },
      yAxis: { type: "value", name: "t/ha", scale: true },
      series: [
        {
          name: "_95_base",
          type: "line",
          stack: "ci95",
          silent: true,
          symbol: "none",
          lineStyle: { opacity: 0 },
          data: band95Base,
        },
        {
          name: "95% interval",
          type: "line",
          stack: "ci95",
          silent: true,
          symbol: "none",
          lineStyle: { opacity: 0 },
          areaStyle: { color: "rgba(124, 58, 237, 0.14)" },
          data: band95Span,
        },
        {
          name: "_80_base",
          type: "line",
          stack: "ci80",
          silent: true,
          symbol: "none",
          lineStyle: { opacity: 0 },
          data: band80Base,
        },
        {
          name: "80% interval",
          type: "line",
          stack: "ci80",
          silent: true,
          symbol: "none",
          lineStyle: { opacity: 0 },
          areaStyle: { color: "rgba(124, 58, 237, 0.28)" },
          data: band80Span,
        },
        {
          name: "Forecast point",
          type: "line",
          symbolSize: 6,
          lineStyle: { color: "#6d28d9", width: 2.5 },
          itemStyle: { color: "#6d28d9" },
          data: pts.map((p) => p.point_estimate),
        },
        {
          name: "Observed actual",
          type: "line",
          symbolSize: 8,
          connectNulls: false,
          lineStyle: { color: "#006a4e", width: 2 },
          itemStyle: { color: "#006a4e" },
          data: pts.map((p) => p.actual_value),
        },
      ],
    };
  }, [districtForecasts, selectedModelSlug]);

  // 3. Boro Harvested Area Forecast (CROP-07).
  const areaModelSlug =
    areaModels.find((m) => m.beats_baselines)?.slug ??
    areaModels.find((m) => m.slug.includes("naive"))?.slug ??
    areaModels[0]?.slug ??
    "";

  const areaForecastOption = useMemo<echarts.EChartsCoreOption>(() => {
    const pts = districtForecasts
      .filter((f) => f.model_slug === areaModelSlug && f.variable_code === "area_ha")
      .sort((a, b) => a.period_start.localeCompare(b.period_start));
    const periods = pts.map((p) => p.period_label);
    return {
      tooltip: {
        trigger: "axis",
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [];
          const idx = typeof list[0]?.dataIndex === "number" ? list[0].dataIndex : -1;
          const p = pts[idx];
          if (!p) return "";
          return [
            `<strong>${p.period_label}</strong>`,
            p.actual_value !== null ? `Observed: <b>${fmtNum(p.actual_value, 0)} ha</b>` : "Observed: pending",
            `Forecast: <b>${fmtNum(p.point_estimate, 0)} ha</b>`,
            `80% interval: ${fmtNum(p.lower_80, 0)} to ${fmtNum(p.upper_80, 0)} ha`,
          ].join("<br/>");
        },
      },
      legend: { top: 0, data: ["Observed area", "Area forecast", "80% interval"] },
      grid: { left: 72, right: 20, top: 36, bottom: 32 },
      xAxis: { type: "category", data: periods },
      yAxis: { type: "value", name: "ha", scale: true },
      series: [
        {
          name: "_a80_base",
          type: "line",
          stack: "a80",
          silent: true,
          symbol: "none",
          lineStyle: { opacity: 0 },
          data: pts.map((p) => p.lower_80),
        },
        {
          name: "80% interval",
          type: "line",
          stack: "a80",
          silent: true,
          symbol: "none",
          lineStyle: { opacity: 0 },
          areaStyle: { color: "rgba(2, 132, 199, 0.22)" },
          data: pts.map((p) => Number((p.upper_80 - p.lower_80).toFixed(2))),
        },
        {
          name: "Area forecast",
          type: "line",
          symbolSize: 6,
          itemStyle: { color: "#0369a1" },
          data: pts.map((p) => p.point_estimate),
        },
        {
          name: "Observed area",
          type: "line",
          symbolSize: 7,
          connectNulls: false,
          itemStyle: { color: "#006a4e" },
          data: pts.map((p) => p.actual_value),
        },
      ],
    };
  }, [areaModelSlug, districtForecasts]);

  // 4. Agroclimatic Context ECharts option (ENV-01 NASA POWER).
  const climateOption = useMemo<echarts.EChartsCoreOption>(() => {
    const labels = climateMonths.map((c) => c.period_label);
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, data: ["Rainfall (mm)", "Mean temp (°C)", "Max temp (°C)"] },
      grid: { left: 56, right: 52, top: 36, bottom: 36 },
      xAxis: { type: "category", data: labels },
      yAxis: [
        { type: "value", name: "mm" },
        { type: "value", name: "°C", min: 5, max: 45 },
      ],
      series: [
        {
          name: "Rainfall (mm)",
          type: "bar",
          yAxisIndex: 0,
          itemStyle: { color: "rgba(14, 165, 233, 0.55)" },
          data: climateMonths.map((c) => c.precip_mm),
        },
        {
          name: "Mean temp (°C)",
          type: "line",
          yAxisIndex: 1,
          symbol: "none",
          lineStyle: { color: "#dc2626", width: 2 },
          data: climateMonths.map((c) => c.temp_mean_c),
        },
        {
          name: "Max temp (°C)",
          type: "line",
          yAxisIndex: 1,
          symbol: "none",
          lineStyle: { color: "#f97316", width: 1.5, type: "dashed" },
          data: climateMonths.map((c) => c.temp_max_c),
        },
      ],
    };
  }, [climateMonths]);

  const activeModel = models.find((m) => m.slug === activeCardSlug) ?? models[0] ?? null;

  if (!summary || crops.length === 0) {
    return (
      <EmptyNotice>
        No crop observations are loaded yet. Run <code>bdtwin ingest-crops-climate</code> to load
        official BRRI/BBS rice statistics and NASA POWER climate series.
      </EmptyNotice>
    );
  }

  return (
    <div className="space-y-6" data-testid="crop-workspace">
      {/* Pilot districts & controls bar */}
      <section className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">{t("pilotDistricts")}</h2>
          {selectedDistrict !== "NATIONAL" && (
            <div className="flex flex-wrap gap-2">
              <Link
                href={`/reports/district/${encodeURIComponent(selectedDistrict)}`}
                data-testid="export-pdf-link"
                className="rounded-md bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800"
              >
                {t("exportPdf")}
              </Link>
              <a
                href={`/api/v1/reports/district/${encodeURIComponent(selectedDistrict)}/markdown`}
                download={`bdtwin-district-${selectedDistrict}.md`}
                data-testid="export-md-link"
                className="rounded-md border border-slate-300 bg-surface px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
              >
                {t("exportMarkdown")}
              </a>
            </div>
          )}
        </div>

        <div className="mb-4 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSelectedDistrict("NATIONAL")}
            className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset ${
              selectedDistrict === "NATIONAL"
                ? "bg-brand-700 text-white ring-brand-700"
                : "bg-slate-50 text-slate-800 ring-slate-300 hover:bg-slate-100"
            }`}
          >
            {t("nationalAll")}
          </button>
          {summary.pilot_districts.map((pd) => {
            const name = formatPlaceName(pd.name_en, pd.name_bn).label;
            const active = selectedDistrict === pd.code;
            return (
              <button
                key={pd.code}
                type="button"
                data-testid={`pilot-chip-${pd.code}`}
                onClick={() => setSelectedDistrict(pd.code)}
                className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset ${
                  active
                    ? "bg-brand-700 text-white ring-brand-700"
                    : "bg-emerald-50 text-emerald-900 ring-emerald-300 hover:bg-emerald-100"
                }`}
              >
                {name} ({pd.code}) · {pd.boro_yield_t_ha !== null ? `${pd.boro_yield_t_ha.toFixed(2)} t/ha` : "NULL"}
              </button>
            );
          })}
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block text-xs font-medium text-slate-700">
            {t("districtFilter")}
            <select
              aria-label={t("districtFilter")}
              value={selectedDistrict}
              onChange={(e) => setSelectedDistrict(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900"
            >
              <option value="NATIONAL">{t("nationalAll")}</option>
              {districts.map((d) => (
                <option key={d.code} value={d.code}>
                  {formatPlaceName(d.name_en, d.name_bn).label} ({d.code})
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs font-medium text-slate-700">
            {t("cropSeason")}
            <select
              aria-label={t("cropSeason")}
              value={selectedCrop}
              onChange={(e) => setSelectedCrop(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900"
            >
              {crops.map((c) => (
                <option key={c.code} value={c.code}>
                  {locale === "bn" && c.name_bn ? `${c.name_bn} (${c.name_en})` : c.name_en}
                  {c.is_pilot ? " · Pilot" : ""}
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs font-medium text-slate-700">
            {t("metricLabel")}
            <select
              aria-label={t("metricLabel")}
              value={metric}
              onChange={(e) => setMetric(e.target.value as MetricKey)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900"
            >
              <option value="yield_t_ha">{t("yieldMetric")}</option>
              <option value="production_mt">{t("productionMetric")}</option>
              <option value="area_ha">{t("areaMetric")}</option>
            </select>
          </label>

          <label className="block text-xs font-medium text-slate-700">
            {t("modelSelect")}
            <select
              aria-label={t("modelSelect")}
              value={selectedModelSlug}
              onChange={(e) => {
                setSelectedModelSlug(e.target.value);
                setActiveCardSlug(e.target.value);
              }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900"
            >
              {yieldModels.map((m) => (
                <option key={m.slug} value={m.slug}>
                  {m.name} {m.beats_baselines ? "(Best RMSE)" : ""}
                </option>
              ))}
            </select>
          </label>
        </div>
        {districtDisplay.isFallback && (
          <p className="mt-2 text-xs text-amber-800">{t("nameBnMissing")}</p>
        )}
      </section>

      {/* Latest national KPIs */}
      <div className="grid gap-4 md:grid-cols-3">
        {summary.national_totals_by_crop.map((row) => (
          <div key={row.crop_code} className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
            <div className="flex items-center justify-between gap-2">
              <p className="text-sm font-semibold text-slate-900">
                {row.crop_name_en} ({row.period_label})
              </p>
              <DataNatureBadge nature="observed" />
            </div>
            <p className="mt-2 text-2xl font-bold text-brand-800">
              {fmtNum(row.total_production_mt / 1_000_000, 2)}{" "}
              <span className="text-sm font-normal text-slate-600">M t (milled)</span>
            </p>
            <p className="mt-1 text-xs text-slate-600">
              Area: {fmtNum(row.total_area_ha / 1_000_000, 2)} M ha · Weighted yield:{" "}
              {fmtNum(row.weighted_yield_t_ha, 3)} t/ha · {row.districts_reporting}/64 districts
            </p>
          </div>
        ))}
      </div>

      {/* Main ECharts Grid */}
      <div className="grid gap-4 xl:grid-cols-2">
        <ProvenanceChart
          testId="chart-historical-rice"
          title={`Historical rice ${METRIC_META[metric].label.toLowerCase()} — ${districtDisplay.label}`}
          subtitle="12 consecutive crop-years (2012-13 to 2023-24) across Aus, Aman, and Boro seasons"
          unit={METRIC_META[metric].unit}
          natures={["observed"]}
          citation={summary.citation ?? "BRRI / BBS Year Book of Agricultural Statistics (2014-2024)"}
          note={
            flaggedNotes.length > 0
              ? `${flaggedNotes.length} flagged/missing observation(s) preserved verbatim (never zero-filled): ${flaggedNotes[0]?.quality_notes}`
              : "Milled/cleaned rice basis. Missing or zero-area yield records stay NULL."
          }
          option={historicalOption}
        />

        {selectedDistrict !== "NATIONAL" ? (
          <ProvenanceChart
            testId="chart-boro-forecast"
            title={`Boro yield backtest & forecast — ${districtDisplay.label}`}
            subtitle={
              loadingDistrict
                ? "Loading district forecast…"
                : `${models.find((m) => m.slug === selectedModelSlug)?.name ?? selectedModelSlug} · 80% & 95% residual-bootstrap intervals`
            }
            unit="t/ha"
            natures={["observed", "forecast"]}
            citation="BRRI/BBS (observed) + bdtwin_models chronological expanding-window panel forecast (NASA POWER climate features)"
            note="Correlational statistical forecast only (supports_causal_claims = false). 2019-20..2023-24 are strictly out-of-sample backtests; 2024-25..2026-27 are forward forecasts."
            option={yieldForecastOption}
          />
        ) : (
          <section className="flex flex-col justify-center rounded-lg border border-slate-200 bg-surface p-6 text-sm text-slate-700 shadow-sm">
            <h3 className="text-base font-semibold text-slate-900">
              Select a district to inspect backtests, uncertainty bands &amp; climate
            </h3>
            <p className="mt-2">
              Boro yield forecasts, harvested-area projections, and NASA POWER agroclimatology are
              modelled at ADM2 district resolution. Choose one of the 4 contrasting CROP-02 pilot
              districts above (Naogaon, Sunamganj, Satkhira, Bandarban) or any of the 64 districts.
            </p>
          </section>
        )}
      </div>

      {selectedDistrict !== "NATIONAL" && (
        <div className="grid gap-4 xl:grid-cols-2">
          <ProvenanceChart
            testId="chart-climate-context"
            title={`Agroclimatic context (ENV-01) — ${districtDisplay.label}`}
            subtitle="Monthly precipitation and 2 m air temperature (2018-2025)"
            unit="mm & °C"
            natures={["estimated"]}
            citation="NASA Langley Research Center POWER Agroclimatology API v2 (0.5° satellite/reanalysis sampled at COD-AB district centroid)"
            note="Reanalysis/satellite estimate — not a BMD synoptic weather station gauge."
            option={climateOption}
          />

          <ProvenanceChart
            testId="chart-area-forecast"
            title={`Boro harvested area forecast (CROP-07) — ${districtDisplay.label}`}
            subtitle="Observed vs. out-of-sample backtest and near-term Boro acreage with 80% interval"
            unit="ha"
            natures={["observed", "forecast"]}
            citation="BRRI/BBS (observed) + bdtwin_models seasonal harvested-area model (CROP-07)"
            note="Seasonal-naive persistence currently achieves lower district area RMSE than linear trend; reported transparently below."
            option={areaForecastOption}
          />
        </div>
      )}

      {/* Baseline vs ML Comparison Table (FCST-01..05) */}
      <section
        data-testid="model-comparison-table"
        className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm"
      >
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Chronological Backtest Comparison (5 Expanding-Origin Folds, 2019-20 to 2023-24)
            </h2>
            <p className="text-xs text-slate-600">
              All models evaluated on identical strictly out-of-sample folds (320 district-seasons).
              Click any model to inspect its complete Model Card (DSS-08).
            </p>
          </div>
          <DataNatureBadge nature="forecast" />
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 text-slate-700">
              <tr>
                <th className="px-3 py-2 font-semibold">Model</th>
                <th className="px-3 py-2 font-semibold">Target</th>
                <th className="px-3 py-2 font-semibold">Role</th>
                <th className="px-3 py-2 text-right font-semibold">MAE</th>
                <th className="px-3 py-2 text-right font-semibold">RMSE</th>
                <th className="px-3 py-2 text-right font-semibold">80% Cov.</th>
                <th className="px-3 py-2 text-right font-semibold">95% Cov.</th>
                <th className="px-3 py-2 font-semibold">Beats baselines?</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {models.map((m) => {
                const mae = readMetric(m.backtest_metrics, ["overall", "mae"]);
                const rmse = readMetric(m.backtest_metrics, ["overall", "rmse"]);
                const c80 = readMetric(m.backtest_metrics, ["overall", "empirical_coverage_80"]);
                const c95 = readMetric(m.backtest_metrics, ["overall", "empirical_coverage_95"]);
                const digits = m.target_variable === "area_ha" ? 0 : 4;
                const isSelected = activeModel?.slug === m.slug;
                return (
                  <tr
                    key={m.slug}
                    onClick={() => setActiveCardSlug(m.slug)}
                    className={`cursor-pointer hover:bg-slate-50 ${isSelected ? "bg-brand-50/60" : ""}`}
                  >
                    <td className="px-3 py-2 font-medium text-brand-800 underline">{m.name}</td>
                    <td className="px-3 py-2 font-mono">{m.target_variable} ({m.target_unit})</td>
                    <td className="px-3 py-2">{m.is_baseline ? "Baseline" : "Candidate ML"}</td>
                    <td className="px-3 py-2 text-right font-mono">{fmtNum(mae, digits)}</td>
                    <td className="px-3 py-2 text-right font-mono font-semibold">{fmtNum(rmse, digits)}</td>
                    <td className="px-3 py-2 text-right font-mono">
                      {c80 !== null ? `${(c80 * 100).toFixed(1)}%` : "n/a"}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {c95 !== null ? `${(c95 * 100).toFixed(1)}%` : "n/a"}
                    </td>
                    <td className="px-3 py-2">
                      {m.beats_baselines ? (
                        <StatusBadge tone="ok">Yes</StatusBadge>
                      ) : (
                        <StatusBadge tone="neutral">No</StatusBadge>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Model Card Viewer (DSS-08, SCI-01) */}
      {activeModel && (
        <section
          data-testid="model-card-viewer"
          className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Model Card (DSS-08): {activeModel.name}
              </h2>
              <p className="font-mono text-xs text-slate-600">
                {activeModel.slug} · seed={activeModel.seed} · split={activeModel.split_strategy} ·
                window {activeModel.training_start} to {activeModel.training_end}
              </p>
            </div>
            <StatusBadge tone="warn">Non-causal · Not peer-reviewed</StatusBadge>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2 text-xs text-slate-700">
              <p>
                <strong>Algorithm:</strong> {activeModel.algorithm}
              </p>
              <p>
                <strong>Target:</strong> <code>{activeModel.target_variable}</code> ({activeModel.target_unit})
              </p>
              <p>
                <strong>Uncertainty method:</strong>{" "}
                {String(activeModel.model_card.uncertainty_method ?? "Residual bootstrap")}
              </p>
              <p>
                <strong>Causal claims supported:</strong>{" "}
                <code>{String(activeModel.model_card.supports_causal_claims ?? false)}</code>
              </p>
              <div>
                <strong>Pilot District Out-of-Sample RMSE ({activeModel.target_unit}):</strong>
                <ul className="mt-1 list-disc pl-5">
                  {Object.entries(
                    (activeModel.backtest_metrics.by_pilot_district as Record<
                      string,
                      { name_en: string; mae: number; rmse: number }
                    >) ?? {},
                  ).map(([code, pm]) => (
                    <li key={code}>
                      {pm.name_en} ({code}): MAE {fmtNum(pm.mae, activeModel.target_variable === "area_ha" ? 0 : 4)},
                      RMSE {fmtNum(pm.rmse, activeModel.target_variable === "area_ha" ? 0 : 4)}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            <div className="space-y-2 text-xs text-slate-700">
              <div>
                <strong>Documented Limitations:</strong>
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  {(Array.isArray(activeModel.model_card.limitations)
                    ? (activeModel.model_card.limitations as string[])
                    : []
                  ).map((lim) => (
                    <li key={lim}>{lim}</li>
                  ))}
                </ul>
              </div>
              <div>
                <strong>Input Dataset Checksums (SHA-256):</strong>
                <ul className="mt-1 space-y-0.5 font-mono text-[11px] text-slate-600">
                  {Object.entries(activeModel.dataset_checksums).map(([k, v]) => (
                    <li key={k}>
                      {k}: {String(v).slice(0, 16)}…
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* FAOSTAT Reconciliation Table (CROP-05) */}
      {summary.reconciliation.length > 0 && (
        <section
          data-testid="faostat-reconciliation"
          className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Cross-Source National Reconciliation (CROP-05): BRRI/BBS vs. FAOSTAT
              </h2>
              <p className="text-xs text-slate-600">
                BRRI/BBS reports cleaned (milled) rice across fiscal crop-years; FAOSTAT reports
                unhusked paddy rice on calendar years (standard milled-to-paddy ratio ≈ 0.667).
              </p>
            </div>
            <DataNatureBadge nature="observed" />
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-700">
                <tr>
                  <th className="px-3 py-2 font-semibold">Crop Year</th>
                  <th className="px-3 py-2 text-right font-semibold">BRRI Area (ha)</th>
                  <th className="px-3 py-2 text-right font-semibold">FAOSTAT Area (ha)</th>
                  <th className="px-3 py-2 text-right font-semibold">Area Diff (%)</th>
                  <th className="px-3 py-2 text-right font-semibold">BRRI Milled (t)</th>
                  <th className="px-3 py-2 text-right font-semibold">FAOSTAT Paddy (t)</th>
                  <th className="px-3 py-2 text-right font-semibold">Milled / Paddy</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono">
                {summary.reconciliation.slice(-6).map((r) => (
                  <tr key={r.crop_year}>
                    <td className="px-3 py-1.5 font-sans font-medium">{r.crop_year}</td>
                    <td className="px-3 py-1.5 text-right">{fmtNum(r.brri_total_area_ha, 0)}</td>
                    <td className="px-3 py-1.5 text-right">{fmtNum(r.faostat_area_ha, 0)}</td>
                    <td className="px-3 py-1.5 text-right">
                      {r.area_difference_pct !== null ? `${r.area_difference_pct > 0 ? "+" : ""}${r.area_difference_pct.toFixed(2)}%` : "NULL"}
                    </td>
                    <td className="px-3 py-1.5 text-right">{fmtNum(r.brri_milled_production_mt, 0)}</td>
                    <td className="px-3 py-1.5 text-right">{fmtNum(r.faostat_paddy_production_mt, 0)}</td>
                    <td className="px-3 py-1.5 text-right">
                      {r.implied_milled_to_paddy_ratio !== null
                        ? r.implied_milled_to_paddy_ratio.toFixed(3)
                        : "NULL"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
