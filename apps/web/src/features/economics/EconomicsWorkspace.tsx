"use client";

import { useEffect, useMemo, useState } from "react";
import type * as echarts from "echarts";

import { ProvenanceChart } from "@/components/charts/EChart";
import { DataNatureBadge } from "@/components/ui/Badges";
import { Card } from "@/components/ui/Panel";
import {
  computeGrossMargin,
  computeInvestmentNpv,
  type GrossMarginInput,
  type InvestmentNpvInput,
} from "@/features/economics/financeMath";
import { browserGet } from "@/lib/api/browser";
import {
  marketPriceSchema,
  pageEnvelope,
  type AdminUnit,
  type CropSummary,
  type EconomicsSummary,
  type MarketPrice,
  type PriceForecastSuite,
  type PriceStage,
} from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

const EMPTY_PRICES: MarketPrice[] = [];

const STAGE_LABEL: Record<PriceStage, string> = {
  retail: "Retail market",
  wholesale: "Wholesale market",
  producer_national: "National producer (FAOSTAT)",
  farm_gate: "Farm-gate",
};

const STAGE_BADGE_STYLE: Record<PriceStage, string> = {
  retail: "bg-sky-50 text-sky-900 ring-sky-300",
  wholesale: "bg-indigo-50 text-indigo-900 ring-indigo-300",
  producer_national: "bg-emerald-50 text-emerald-900 ring-emerald-300",
  farm_gate: "bg-amber-50 text-amber-900 ring-amber-300",
};

interface Props {
  summary: EconomicsSummary;
  forecasts: PriceForecastSuite | null;
  cropSummary: CropSummary | null;
  districts: AdminUnit[];
}

export function EconomicsWorkspace({ summary, forecasts, cropSummary, districts }: Props) {
  const { formatPlaceName } = useLocale();
  const [selectedCommodityKey, setSelectedCommodityKey] = useState<string>("rice_coarse::retail");
  const [selectedDistrict, setSelectedDistrict] = useState<string>("NATIONAL");
  const [selectedModelSlug, setSelectedModelSlug] = useState<string>(
    forecasts?.models.find((m) => m.beats_baselines)?.slug ?? forecasts?.models[0]?.slug ?? "",
  );
  const [showModelCard, setShowModelCard] = useState<boolean>(false);

  const [commodityCode, priceStage] = selectedCommodityKey.split("::") as [string, PriceStage];
  const isProducer = priceStage === "producer_national";

  const priceQueryKey = `${commodityCode}|${priceStage}|${isProducer ? "NATIONAL" : selectedDistrict}`;
  const [priceState, setPriceState] = useState<{ key: string; rows: MarketPrice[] }>({
    key: "",
    rows: [],
  });

  useEffect(() => {
    let cancelled = false;
    const params = new URLSearchParams({
      commodity_code: commodityCode,
      price_stage: priceStage,
      limit: "500",
    });
    if (isProducer || selectedDistrict === "NATIONAL") {
      params.set("national_only", "true");
    } else {
      params.set("admin_code", selectedDistrict);
    }
    if (!isProducer) {
      params.set("start_year", "2016");
    }
    void browserGet(`/economics/prices?${params.toString()}`, pageEnvelope(marketPriceSchema)).then(
      (res) => {
        if (cancelled) return;
        setPriceState({ key: priceQueryKey, rows: res.ok ? res.data.data : [] });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [commodityCode, priceStage, isProducer, selectedDistrict, priceQueryKey]);

  const priceRows = priceState.key === priceQueryKey ? priceState.rows : EMPTY_PRICES;
  const priceLoading = priceState.key !== priceQueryKey;

  // Interactive Gross Margin Calculator (ECON-03 / ECON-04 / ECON-06)
  const nationalBoroYield =
    cropSummary?.national_totals_by_crop.find((c) => c.crop_code === "rice_boro")
      ?.weighted_yield_t_ha ?? 4.35;

  const [gmInput, setGmInput] = useState<GrossMarginInput>({
    yieldTHa: Number(nationalBoroYield.toFixed(2)),
    farmGatePriceBdtPerKg: 32,
    seedCostBdtHa: 4500,
    fertilizerCostBdtHa: 18500,
    irrigationCostBdtHa: 24000,
    labourCostBdtHa: 48000,
    otherCostBdtHa: 7500,
  });

  const gmResult = useMemo(() => computeGrossMargin(gmInput), [gmInput]);

  // Interactive Investment NPV Calculator (FIN-02 / FIN-05)
  const [npvInput, setNpvInput] = useState<InvestmentNpvInput>({
    initialCapexBdt: 15_000_000,
    annualOpexBdt: 1_500_000,
    annualBenefitBdt: 4_200_000,
    horizonYears: 10,
    discountRate: 0.08,
  });

  const npvResult = useMemo(() => computeInvestmentNpv(npvInput), [npvInput]);

  const selectedSnapshot = summary.commodities.find(
    (c) => c.commodity_code === commodityCode && c.price_stage === priceStage,
  );
  const riceRetailSnap = summary.commodities.find(
    (c) => c.commodity_code === "rice_coarse" && c.price_stage === "retail",
  );
  const riceWholesaleSnap = summary.commodities.find(
    (c) => c.commodity_code === "rice_coarse" && c.price_stage === "wholesale",
  );
  const riceProducerSnap = summary.commodities.find(
    (c) => c.commodity_code === "rice_paddy_producer",
  );

  const selectedDistrictObj = districts.find((d) => d.code === selectedDistrict) ?? null;
  const districtLabel = selectedDistrictObj
    ? formatPlaceName(selectedDistrictObj.name_en, selectedDistrictObj.name_bn).label
    : "National mean";

  const priceOption = useMemo<echarts.EChartsCoreOption>(() => {
    const labels = priceRows.map((r) => r.period_label);
    const values = priceRows.map((r) => r.value);
    const unit = selectedSnapshot?.unit ?? priceRows[0]?.unit ?? "BDT/kg";
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 56, right: 20, top: 24, bottom: 48 },
      xAxis: { type: "category", data: labels, axisLabel: { rotate: 30 } },
      yAxis: { type: "value", name: unit, scale: true },
      series: [
        {
          name: `${selectedSnapshot?.commodity_name ?? commodityCode} (${STAGE_LABEL[priceStage]})`,
          type: "line",
          smooth: false,
          showSymbol: priceRows.length < 36,
          data: values,
          lineStyle: { width: 2.2, color: "#0f766e" },
          itemStyle: { color: "#0f766e" },
          areaStyle: { color: "rgba(15, 118, 110, 0.08)" },
        },
      ],
    };
  }, [priceRows, selectedSnapshot, commodityCode, priceStage]);

  const activeModel =
    forecasts?.models.find((m) => m.slug === selectedModelSlug) ?? forecasts?.models[0] ?? null;

  const forecastOption = useMemo<echarts.EChartsCoreOption>(() => {
    if (!forecasts || !activeModel) return {};
    const histMap = new Map(forecasts.history.map((h) => [h.period_label, h.value]));
    const fMap = new Map(activeModel.forecasts.map((f) => [f.period_label, f]));
    const periods = Array.from(new Set([...histMap.keys(), ...fMap.keys()])).sort();

    const actuals = periods.map((p) => histMap.get(p) ?? fMap.get(p)?.actual_value ?? null);
    const points = periods.map((p) => fMap.get(p)?.point_estimate ?? null);
    const lo95 = periods.map((p) => fMap.get(p)?.lower_95 ?? null);
    const band95 = periods.map((p) => {
      const f = fMap.get(p);
      return f ? Number((f.upper_95 - f.lower_95).toFixed(2)) : null;
    });
    const lo80 = periods.map((p) => fMap.get(p)?.lower_80 ?? null);
    const band80 = periods.map((p) => {
      const f = fMap.get(p);
      return f ? Number((f.upper_80 - f.lower_80).toFixed(2)) : null;
    });

    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 52, right: 18, top: 36, bottom: 48 },
      xAxis: { type: "category", data: periods, axisLabel: { rotate: 30 } },
      yAxis: { type: "value", name: forecasts.unit, scale: true },
      series: [
        {
          name: "95% base",
          type: "line",
          stack: "ci95",
          data: lo95,
          symbol: "none",
          lineStyle: { opacity: 0 },
          tooltip: { show: false },
        },
        {
          name: "95% interval",
          type: "line",
          stack: "ci95",
          data: band95,
          symbol: "none",
          lineStyle: { opacity: 0 },
          areaStyle: { color: "rgba(37, 99, 235, 0.14)" },
        },
        {
          name: "80% base",
          type: "line",
          stack: "ci80",
          data: lo80,
          symbol: "none",
          lineStyle: { opacity: 0 },
          tooltip: { show: false },
        },
        {
          name: "80% interval",
          type: "line",
          stack: "ci80",
          data: band80,
          symbol: "none",
          lineStyle: { opacity: 0 },
          areaStyle: { color: "rgba(37, 99, 235, 0.25)" },
        },
        {
          name: "Observed WFP retail",
          type: "line",
          data: actuals,
          showSymbol: false,
          lineStyle: { width: 2, color: "#0f172a" },
          itemStyle: { color: "#0f172a" },
        },
        {
          name: activeModel.name,
          type: "line",
          data: points,
          showSymbol: false,
          lineStyle: { width: 2.2, type: "dashed", color: "#2563eb" },
          itemStyle: { color: "#2563eb" },
        },
      ],
    };
  }, [forecasts, activeModel]);

  const sensitivityOption = useMemo<echarts.EChartsCoreOption>(() => {
    const drivers = gmResult.sensitivity.map((s) => s.driver).reverse();
    const minus = gmResult.sensitivity.map((s) => s.minus15Margin - gmResult.grossMarginBdtHa).reverse();
    const plus = gmResult.sensitivity.map((s) => s.plus15Margin - gmResult.grossMarginBdtHa).reverse();
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 145, right: 20, top: 32, bottom: 28 },
      xAxis: { type: "value", name: "Δ Margin (BDT/ha)" },
      yAxis: { type: "category", data: drivers },
      series: [
        { name: "-15% input/output", type: "bar", data: minus, itemStyle: { color: "#dc2626" } },
        { name: "+15% input/output", type: "bar", data: plus, itemStyle: { color: "#059669" } },
      ],
    };
  }, [gmResult]);

  const npvOption = useMemo<echarts.EChartsCoreOption>(() => {
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 72, right: 20, top: 24, bottom: 32 },
      xAxis: {
        type: "category",
        data: npvResult.discountCurve.map((d) => `${d.ratePct}%`),
        name: "Discount rate",
      },
      yAxis: { type: "value", name: "NPV (million BDT)" },
      series: [
        {
          name: "NPV (million BDT)",
          type: "bar",
          data: npvResult.discountCurve.map((d) => ({
            value: Number((d.npvBdt / 1_000_000).toFixed(2)),
            itemStyle: { color: d.npvBdt >= 0 ? "#0f766e" : "#dc2626" },
          })),
        },
      ],
    };
  }, [npvResult]);

  const overallMetrics = (activeModel?.backtest_metrics?.overall ?? {}) as Record<string, number>;

  return (
    <div className="space-y-6" data-testid="economics-workspace">
      {/* KPI strip */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card title="Coarse rice (retail)" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {riceRetailSnap?.latest_value?.toFixed(2) ?? "NULL"}{" "}
            <span className="text-xs font-normal text-slate-600">BDT/kg</span>
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Period: <strong>{riceRetailSnap?.latest_period ?? "—"}</strong> · YoY:{" "}
            <strong>
              {riceRetailSnap?.yoy_change_pct != null
                ? `${riceRetailSnap.yoy_change_pct >= 0 ? "+" : ""}${riceRetailSnap.yoy_change_pct}%`
                : "n/a"}
            </strong>
          </p>
          <p className="mt-1 text-[11px] text-sky-800">Retail market price (not farm-gate)</p>
        </Card>

        <Card title="Coarse rice (wholesale)" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {riceWholesaleSnap?.latest_value?.toFixed(2) ?? "NULL"}{" "}
            <span className="text-xs font-normal text-slate-600">BDT/kg</span>
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Period: <strong>{riceWholesaleSnap?.latest_period ?? "—"}</strong> · Normalized from
            100 KG lots
          </p>
          <p className="mt-1 text-[11px] text-indigo-800">Wholesale market price (WFP VAM)</p>
        </Card>

        <Card title="Paddy rice producer" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {riceProducerSnap?.latest_value
              ? Math.round(riceProducerSnap.latest_value).toLocaleString()
              : "NULL"}{" "}
            <span className="text-xs font-normal text-slate-600">BDT/t</span>
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Year: <strong>{riceProducerSnap?.latest_period ?? "—"}</strong> · ADM0 national
            annual
          </p>
          <p className="mt-1 text-[11px] text-emerald-800">FAOSTAT Producer Prices (CC BY-IGO)</p>
        </Card>

        <Card title="WFP district coverage" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {summary.wfp_districts_reporting} / 64{" "}
            <span className="text-xs font-normal text-slate-600">districts</span>
          </p>
          <p className="mt-1 text-xs text-amber-800">
            Missing (kept NULL): Patuakhali (<code>BD1078</code>)
          </p>
          <p className="mt-1 text-[11px] text-slate-600">
            Latest WFP month: {summary.wfp_latest_period ?? "—"}
          </p>
        </Card>
      </div>

      {/* Scientific Honesty Banner */}
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950">
        <p className="font-semibold">Data scope &amp; transparent gap disclosures</p>
        <ul className="mt-1 list-disc space-y-1 pl-5">
          {summary.data_gap_notices.map((notice) => (
            <li key={notice}>{notice}</li>
          ))}
        </ul>
      </div>

      {/* Section 1: Observed WFP & FAOSTAT Market Prices */}
      <div className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
        <div className="flex flex-wrap items-end gap-4">
          <div className="min-w-0 max-w-full">
            <label htmlFor="econ-commodity" className="block text-xs font-semibold text-slate-700">
              Commodity &amp; Price Stage
            </label>
            <select
              id="econ-commodity"
              value={selectedCommodityKey}
              onChange={(e) => setSelectedCommodityKey(e.target.value)}
              className="mt-1 w-full max-w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900 sm:w-auto"
            >
              {summary.commodities.map((c) => {
                const key = `${c.commodity_code}::${c.price_stage}`;
                return (
                  <option key={key} value={key}>
                    {c.commodity_name} — {STAGE_LABEL[c.price_stage]} ({c.unit})
                  </option>
                );
              })}
            </select>
          </div>

          <div className="min-w-0 max-w-full">
            <label htmlFor="econ-district" className="block text-xs font-semibold text-slate-700">
              Geography
            </label>
            <select
              id="econ-district"
              disabled={isProducer}
              value={isProducer ? "NATIONAL" : selectedDistrict}
              onChange={(e) => setSelectedDistrict(e.target.value)}
              className="mt-1 w-full max-w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900 disabled:bg-slate-100 sm:w-auto"
            >
              <option value="NATIONAL">National mean (all reporting markets)</option>
              {districts.map((d) => {
                const fmt = formatPlaceName(d.name_en, d.name_bn);
                return (
                  <option key={d.code} value={d.code}>
                    {fmt.label} ({d.code})
                    {d.code === "BD1078" ? " — NULL in WFP" : ""}
                  </option>
                );
              })}
            </select>
          </div>

          <span
            className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset ${STAGE_BADGE_STYLE[priceStage]}`}
          >
            Price stage: {STAGE_LABEL[priceStage]}
          </span>
        </div>

        {selectedDistrict === "BD1078" && !isProducer && (
          <p
            data-testid="patuakhali-null-notice"
            className="mt-3 rounded border border-amber-300 bg-amber-50 p-2.5 text-xs text-amber-900"
          >
            <strong>Patuakhali (BD1078) has NULL market price coverage in WFP VAM.</strong> In
            accordance with scientific-integrity policy, missing districts are never imputed or
            substituted from neighbouring districts.
          </p>
        )}

        <div className="mt-4">
          {priceLoading ? (
            <p className="py-10 text-center text-sm text-slate-600">Loading market price series…</p>
          ) : priceRows.length === 0 ? (
            <p className="py-10 text-center text-sm text-slate-600">
              No observed price rows exist for {districtLabel} ({selectedSnapshot?.commodity_name},{" "}
              {STAGE_LABEL[priceStage]}). Kept NULL.
            </p>
          ) : (
            <ProvenanceChart
              testId="economics-price-chart"
              title={`${selectedSnapshot?.commodity_name ?? commodityCode} — ${districtLabel}`}
              subtitle={`${STAGE_LABEL[priceStage]} · ${priceRows.length} observed periods`}
              unit={selectedSnapshot?.unit ?? "BDT/kg"}
              natures={["observed"]}
              citation={
                isProducer
                  ? (summary.faostat_citation ?? "FAOSTAT Producer Prices (CC BY-IGO 3.0)")
                  : (summary.wfp_citation ?? "WFP VAM via HDX (CC BY-IGO 3.0)")
              }
              note={
                isProducer
                  ? "FAOSTAT national annual producer prices (ADM0)."
                  : "WFP/DAM retail or wholesale market price — never conflated with farm-gate price."
              }
              option={priceOption}
            />
          )}
        </div>
      </div>

      {/* Section 2: MKT-03 Rice Retail Price Forecasting */}
      {forecasts && activeModel && (
        <div className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Coarse rice retail price forecast (MKT-03)
              </h2>
              <p className="text-xs text-slate-600">
                Chronological 24-month rolling-origin backtest + 12-month forecast with 2,000-draw
                empirical residual-bootstrap 80%/95% intervals.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label htmlFor="price-model-select" className="text-xs font-semibold text-slate-700">
                Model:
              </label>
              <select
                id="price-model-select"
                value={activeModel.slug}
                onChange={(e) => setSelectedModelSlug(e.target.value)}
                className="rounded-md border border-slate-300 bg-surface px-2.5 py-1 text-xs text-slate-900"
              >
                {forecasts.models.map((m) => (
                  <option key={m.slug} value={m.slug}>
                    {m.name} {m.beats_baselines ? "(beats baseline)" : "(baseline)"}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => setShowModelCard((v) => !v)}
                className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
              >
                {showModelCard ? "Hide Model Card" : "Inspect Model Card"}
              </button>
            </div>
          </div>

          <div className="mb-3 grid gap-3 sm:grid-cols-4">
            <div className="rounded bg-slate-50 p-2.5 text-xs">
              <span className="text-slate-600">OOS MAE</span>
              <p className="font-mono text-base font-semibold text-slate-900">
                {overallMetrics.mae?.toFixed(2) ?? "—"} BDT/kg
              </p>
            </div>
            <div className="rounded bg-slate-50 p-2.5 text-xs">
              <span className="text-slate-600">OOS RMSE</span>
              <p className="font-mono text-base font-semibold text-slate-900">
                {overallMetrics.rmse?.toFixed(2) ?? "—"} BDT/kg
              </p>
            </div>
            <div className="rounded bg-slate-50 p-2.5 text-xs">
              <span className="text-slate-600">Empirical 80% coverage</span>
              <p className="font-mono text-base font-semibold text-slate-900">
                {overallMetrics.empirical_coverage_80 != null
                  ? `${(overallMetrics.empirical_coverage_80 * 100).toFixed(1)}%`
                  : "—"}
              </p>
            </div>
            <div className="rounded bg-slate-50 p-2.5 text-xs">
              <span className="text-slate-600">Causal claims</span>
              <p className="font-mono text-base font-semibold text-amber-800">false (univariate)</p>
            </div>
          </div>

          <ProvenanceChart
            testId="economics-forecast-chart"
            title={`${forecasts.commodity_name} — ${activeModel.name}`}
            subtitle="National monthly retail mean (63 reporting districts; Patuakhali BD1078 absent)"
            unit={forecasts.unit}
            natures={["observed", "forecast"]}
            citation="WFP VAM retail prices + bdtwin_models chronological forecast suite (seed=20261227)"
            note="Univariate seasonal forecast only; excludes import tariffs, PFDS procurement, and exchange-rate shocks. Not government-certified."
            option={forecastOption}
          />

          {showModelCard && (
            <pre className="mt-3 max-h-64 overflow-auto rounded bg-slate-900 p-3 text-[11px] text-slate-100">
              {JSON.stringify(activeModel.model_card, null, 2)}
            </pre>
          )}
        </div>
      )}

      {/* Section 3: Interactive Gross Margin & Investment NPV Calculators */}
      <div className="grid gap-6 xl:grid-cols-2">
        {/* Gross Margin (ECON-03, ECON-04, ECON-06) */}
        <section
          data-testid="gross-margin-calculator"
          className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm"
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Gross margin &amp; sensitivity calculator (ECON-03/04/06)
              </h2>
              <p className="text-xs text-slate-600">
                Seeded with observed national Boro yield ({nationalBoroYield.toFixed(2)} t/ha).
                Edit farm-gate price and input costs below.
              </p>
            </div>
            <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900 ring-1 ring-inset ring-amber-300">
              User assumption (ECON-02 gap)
            </span>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
            {(
              [
                ["yieldTHa", "Yield (t/ha)", 0.1],
                ["farmGatePriceBdtPerKg", "Farm-gate price (BDT/kg)", 1],
                ["seedCostBdtHa", "Seed (BDT/ha)", 500],
                ["fertilizerCostBdtHa", "Fertilizer (BDT/ha)", 500],
                ["irrigationCostBdtHa", "Irrigation (BDT/ha)", 1000],
                ["labourCostBdtHa", "Labour (BDT/ha)", 1000],
              ] as const
            ).map(([field, label, step]) => (
              <label key={field} className="block">
                <span className="font-medium text-slate-700">{label}</span>
                <input
                  type="number"
                  step={step}
                  min={0}
                  value={gmInput[field]}
                  onChange={(e) =>
                    setGmInput((prev) => ({ ...prev, [field]: Number(e.target.value) || 0 }))
                  }
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
                />
              </label>
            ))}
          </div>

          <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded bg-slate-50 p-2 text-xs">
              <span className="text-slate-600">Revenue</span>
              <p className="font-mono text-sm font-bold text-slate-900">
                {gmResult.revenueBdtHa.toLocaleString()} BDT/ha
              </p>
            </div>
            <div className="rounded bg-slate-50 p-2 text-xs">
              <span className="text-slate-600">Total cost</span>
              <p className="font-mono text-sm font-bold text-slate-900">
                {gmResult.totalCostBdtHa.toLocaleString()} BDT/ha
              </p>
            </div>
            <div className="rounded bg-emerald-50 p-2 text-xs">
              <span className="text-emerald-900">Gross margin</span>
              <p
                data-testid="gross-margin-value"
                className={`font-mono text-sm font-bold ${
                  gmResult.grossMarginBdtHa >= 0 ? "text-emerald-800" : "text-red-700"
                }`}
              >
                {gmResult.grossMarginBdtHa.toLocaleString()} BDT/ha
              </p>
            </div>
            <div className="rounded bg-slate-50 p-2 text-xs">
              <span className="text-slate-600">Unit cost / BCR</span>
              <p className="font-mono text-sm font-bold text-slate-900">
                {gmResult.unitCostBdtPerKg ?? "—"} BDT/kg · {gmResult.benefitCostRatio ?? "—"}x
              </p>
            </div>
          </div>

          <div className="mt-4">
            <ProvenanceChart
              title="±15% Gross margin sensitivity (ECON-06)"
              unit="Δ BDT/ha"
              natures={["scenario"]}
              citation="User-entered cost & farm-gate assumptions (ECON-02 has no open official API)"
              option={sensitivityOption}
              heightClass="h-56"
            />
          </div>
        </section>

        {/* Investment NPV (FIN-02, FIN-05) */}
        <section
          data-testid="npv-calculator"
          className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm"
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Investment NPV &amp; discount sensitivity (FIN-02/05)
              </h2>
              <p className="text-xs text-slate-600">
                Evaluates agricultural capital projects (e.g., canal lining, solar irrigation, cold
                storage) using discounted cash flows.
              </p>
            </div>
            <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900 ring-1 ring-inset ring-amber-300">
              User assumption (FIN-01 gap)
            </span>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
            <label className="block">
              <span className="font-medium text-slate-700">Initial Capex (BDT)</span>
              <input
                type="number"
                step={500_000}
                min={0}
                value={npvInput.initialCapexBdt}
                onChange={(e) =>
                  setNpvInput((p) => ({ ...p, initialCapexBdt: Number(e.target.value) || 0 }))
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
              />
            </label>
            <label className="block">
              <span className="font-medium text-slate-700">Annual Opex (BDT/yr)</span>
              <input
                type="number"
                step={100_000}
                min={0}
                value={npvInput.annualOpexBdt}
                onChange={(e) =>
                  setNpvInput((p) => ({ ...p, annualOpexBdt: Number(e.target.value) || 0 }))
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
              />
            </label>
            <label className="block">
              <span className="font-medium text-slate-700">Annual Benefit (BDT/yr)</span>
              <input
                type="number"
                step={100_000}
                min={0}
                value={npvInput.annualBenefitBdt}
                onChange={(e) =>
                  setNpvInput((p) => ({ ...p, annualBenefitBdt: Number(e.target.value) || 0 }))
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
              />
            </label>
            <label className="block">
              <span className="font-medium text-slate-700">Horizon (years)</span>
              <input
                type="number"
                step={1}
                min={1}
                max={30}
                value={npvInput.horizonYears}
                onChange={(e) =>
                  setNpvInput((p) => ({ ...p, horizonYears: Number(e.target.value) || 1 }))
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
              />
            </label>
            <label className="block">
              <span className="font-medium text-slate-700">Discount rate (%)</span>
              <input
                type="number"
                step={1}
                min={1}
                max={25}
                value={Math.round(npvInput.discountRate * 100)}
                onChange={(e) =>
                  setNpvInput((p) => ({
                    ...p,
                    discountRate: (Number(e.target.value) || 0) / 100,
                  }))
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
              />
            </label>
          </div>

          <div className="mt-4 grid grid-cols-3 gap-2.5">
            <div className="rounded bg-emerald-50 p-2 text-xs">
              <span className="text-emerald-900">Net Present Value</span>
              <p
                data-testid="npv-value"
                className={`font-mono text-sm font-bold ${
                  npvResult.npvBdt >= 0 ? "text-emerald-800" : "text-red-700"
                }`}
              >
                {(npvResult.npvBdt / 1_000_000).toFixed(2)} M BDT
              </p>
            </div>
            <div className="rounded bg-slate-50 p-2 text-xs">
              <span className="text-slate-600">Discounted BCR</span>
              <p className="font-mono text-sm font-bold text-slate-900">
                {npvResult.bcr ?? "—"}x
              </p>
            </div>
            <div className="rounded bg-slate-50 p-2 text-xs">
              <span className="text-slate-600">Discounted payback</span>
              <p className="font-mono text-sm font-bold text-slate-900">
                {npvResult.paybackYear != null ? `Year ${npvResult.paybackYear}` : "Beyond horizon"}
              </p>
            </div>
          </div>

          <div className="mt-4">
            <ProvenanceChart
              title="NPV sensitivity across discount rates (4%–12%)"
              unit="million BDT"
              natures={["scenario"]}
              citation="Deterministic DCF formula: NPV = Σ(B_t - C_t)/(1+r)^t (FIN-01 MoF budgets remain an agency gap)"
              option={npvOption}
              heightClass="h-56"
            />
          </div>
        </section>
      </div>
    </div>
  );
}
