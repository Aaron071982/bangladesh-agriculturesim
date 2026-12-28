import Link from "next/link";
import { Suspense } from "react";

import { DataNatureBadge, DataNatureLegend } from "@/components/ui/Badges";
import { Card, PageHeader, PlaceholderPanel } from "@/components/ui/Panel";
import { CatalogCard, GeographyCard, SystemStatusCard } from "@/features/dashboard/StatusCards";
import { NationalMap } from "@/features/map/NationalMap";
import {
  getAdminSummary,
  getCropSummary,
  getEconomicsSummary,
  getFoodBalanceSummary,
  getReadiness,
  getWaterSummary,
  listDatasets,
  listForecastModels,
  listScenarios,
} from "@/lib/api/endpoints";

export const dynamic = "force-dynamic";

export default async function NationalOverviewPage() {
  const [
    readiness,
    summary,
    datasets,
    cropSummary,
    models,
    econSummary,
    waterSummary,
    foodSummary,
    scenariosRes,
  ] = await Promise.all([
    getReadiness(),
    getAdminSummary(),
    listDatasets(),
    getCropSummary(),
    listForecastModels(),
    getEconomicsSummary(),
    getWaterSummary(),
    getFoodBalanceSummary(),
    listScenarios(),
  ]);

  const liveCrop = cropSummary.ok && cropSummary.data.data.national_totals_by_crop.length > 0
    ? cropSummary.data.data
    : null;
  const liveModels = models.ok ? models.data.data : [];
  const liveEcon = econSummary.ok && econSummary.data.data.commodities.length > 0
    ? econSummary.data.data
    : null;
  const liveWater = waterSummary.ok && waterSummary.data.data.districts_with_water_balance > 0
    ? waterSummary.data.data
    : null;
  const liveFood = foodSummary.ok && foodSummary.data.data.items.length > 0
    ? foodSummary.data.data
    : null;
  const liveScenarios = scenariosRes.ok ? scenariosRes.data.data : [];
  const riceRetail = liveEcon?.commodities.find(
    (c) => c.commodity_code === "rice_coarse" && c.price_stage === "retail",
  );
  const riceFbs = liveFood?.items.find((i) => i.item_code === "rice_products");

  return (
    <>
      <PageHeader
        title="National overview"
        description="Live national platform overview combining COD-AB administrative geography, official BRRI/BBS rice statistics, NASA POWER agroclimatology, and chronologically backtested Boro yield forecasts."
      />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <SystemStatusCard result={readiness} />
        <GeographyCard result={summary} />
        <CatalogCard result={datasets} />
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-3">
        <Card title="Bangladesh map" className="xl:col-span-2">
          <Suspense fallback={<div className="flex h-80 items-center justify-center text-sm text-slate-600">Loading map…</div>}>
            <NationalMap variant="overview" />
          </Suspense>
        </Card>
        <Card title="How to read data in this platform">
          <DataNatureLegend />
        </Card>
      </div>

      <h2 className="mb-3 mt-8 text-lg font-semibold">Agricultural intelligence</h2>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {liveCrop ? (
          <Card title="Crop production" badge={<DataNatureBadge nature="observed" />}>
            <p className="text-xs text-slate-600">
              Latest observed crop-year: <strong>{liveCrop.latest_crop_year}</strong> (milled rice)
            </p>
            <ul className="mt-2 space-y-1.5 text-xs">
              {liveCrop.national_totals_by_crop.map((row) => (
                <li key={row.crop_code} className="flex justify-between gap-2">
                  <span className="font-medium text-slate-800">{row.crop_name_en}</span>
                  <span className="font-mono text-brand-800">
                    {(row.total_production_mt / 1_000_000).toFixed(2)} M t ·{" "}
                    {row.weighted_yield_t_ha?.toFixed(2) ?? "NULL"} t/ha
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[11px] text-slate-600">
              Source: BRRI / BBS Yearbooks (64 districts).
            </p>
            <Link
              href="/crops"
              className="mt-2 inline-block text-xs font-semibold text-brand-700 underline"
            >
              Open Crop &amp; Forecast Workspace →
            </Link>
          </Card>
        ) : (
          <PlaceholderPanel
            title="Crop production"
            plannedPhase="Phase 3 (crop intelligence)"
            description="Seasonal area, yield and production by district, with source citation per figure."
            requires={["Verified BRRI/BBS crop statistics", "District boundary crosswalk"]}
          />
        )}

        {liveModels.length > 0 ? (
          <Card title="Climate & Boro forecasts" badge={<DataNatureBadge nature="forecast" />}>
            <p className="text-xs text-slate-700">
              <strong>64 districts</strong> · NASA POWER monthly agroclimatology (2012-2025,{" "}
              <em>Estimated</em>) + <strong>{liveModels.length} backtested models</strong> across 5
              expanding-origin folds.
            </p>
            <p className="mt-2 text-xs text-slate-600">
              Leading Boro yield model:{" "}
              <code className="font-mono">
                {liveModels.find((m) => m.target_variable === "yield_t_ha" && m.beats_baselines)?.slug ??
                  liveModels[0]?.slug}
              </code>
            </p>
            <Link
              href="/crops"
              className="mt-3 inline-block text-xs font-semibold text-brand-700 underline"
            >
              Inspect backtests &amp; model cards →
            </Link>
          </Card>
        ) : (
          <PlaceholderPanel
            title="Climate & hazards"
            plannedPhase="Phase 3/5 (environment)"
            description="Rainfall, drought indices, flood exposure and salinity overlays."
            requires={["NASA POWER agroclimatology", "Hazard layer validation"]}
          />
        )}

        {liveEcon ? (
          <Card title="Market prices & economics" badge={<DataNatureBadge nature="observed" />}>
            <p className="text-xs text-slate-700">
              Coarse rice (retail):{" "}
              <strong className="font-mono text-brand-800">
                {riceRetail?.latest_value?.toFixed(2) ?? "—"} BDT/kg
              </strong>{" "}
              ({riceRetail?.latest_period ?? liveEcon.wfp_latest_period})
            </p>
            <p className="mt-1.5 text-xs text-slate-600">
              WFP VAM retail/wholesale across <strong>{liveEcon.wfp_districts_reporting}/64</strong>{" "}
              districts (Patuakhali <code>BD1078</code> NULL) + FAOSTAT producer prices + MKT-03
              forecasts &amp; NPV/margin tools.
            </p>
            <Link
              href="/economics"
              className="mt-3 inline-block text-xs font-semibold text-brand-700 underline"
            >
              Open Economics &amp; Finance →
            </Link>
          </Card>
        ) : (
          <PlaceholderPanel
            title="Market prices & economics"
            plannedPhase="Phase 4 (economics)"
            description="WFP market prices, FAOSTAT producer prices, gross margin & NPV calculators."
            requires={["WFP & FAOSTAT price ingestion"]}
          />
        )}

        {liveWater ? (
          <Card title="Water, drought & soil" badge={<DataNatureBadge nature="estimated" />}>
            <p className="text-xs text-slate-700">
              National Boro gross irrigation ({liveWater.latest_crop_year}):{" "}
              <strong className="font-mono text-brand-800">
                {liveWater.national_boro_gross_irrigation_mcm != null
                  ? `${(liveWater.national_boro_gross_irrigation_mcm / 1000).toFixed(2)} km³`
                  : "—"}
              </strong>{" "}
              (η={liveWater.irrigation_efficiency})
            </p>
            <p className="mt-1.5 text-xs text-slate-600">
              64 districts · 30-yr SPI-3/SPEI-3, FAO EVE flood exposure &amp; SoilGrids 2.0 topsoil
              (BWDB gauges &amp; SRDI salinity remain blocked).
            </p>
            <Link
              href="/water"
              className="mt-3 inline-block text-xs font-semibold text-brand-700 underline"
            >
              Open Water, Climate &amp; Soil →
            </Link>
          </Card>
        ) : (
          <PlaceholderPanel
            title="Water, drought & soil"
            plannedPhase="Phase 5 (water & environment)"
            description="FAO-56 irrigation demand, 30-year SPI/SPEI drought, flood exposure & soil."
            requires={["NASA POWER 30-yr & FAO EVE ingestion"]}
          />
        )}
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {liveFood ? (
          <Card title="National food balance" badge={<DataNatureBadge nature="observed" />}>
            <p className="text-xs text-slate-700">
              Rice self-sufficiency ({riceFbs?.latest_year ?? liveFood.latest_year}):{" "}
              <strong className="font-mono text-brand-800">
                {riceFbs?.self_sufficiency_pct?.toFixed(1) ?? "—"}%
              </strong>{" "}
              ·{" "}
              <strong className="font-mono">
                {riceFbs?.food_supply_kcal_capita_day?.toFixed(0) ?? "—"} kcal/cap/d
              </strong>
            </p>
            <p className="mt-1.5 text-xs text-slate-600">
              FAOSTAT national food balance across <strong>{liveFood.items.length}</strong> staple
              commodity groups (production, imports, domestic supply, SSR &amp; IDR).
            </p>
            <Link
              href="/food-security"
              className="mt-3 inline-block text-xs font-semibold text-brand-700 underline"
            >
              Open Food Security &amp; Balance →
            </Link>
          </Card>
        ) : (
          <PlaceholderPanel
            title="National food balance sheet"
            plannedPhase="Phase 6 (food security)"
            description="Production, imports, stocks, per-capita availability & import gap."
            requires={["FAOSTAT Food Balance Sheet ingestion"]}
          />
        )}

        <Card title="Policy simulation laboratory" badge={<DataNatureBadge nature="scenario" />}>
          <p className="text-xs text-slate-700">
            Reproducible 10-stage FAO-33 &amp; food-balance policy simulator backed by Redis async
            worker, RBAC, and append-only audit trail.{" "}
            {liveScenarios.length > 0 && (
              <strong>{liveScenarios.length} saved scenario run(s)</strong>
            )}
          </p>
          <p className="mt-1.5 text-xs text-slate-600">
            Compare hypothetical rainfall, warming, irrigation efficiency &amp; subsidy trade-offs
            with 80%/95% uncertainty bands and printable PDF/Markdown policy briefs.
          </p>
          <Link
            href="/scenarios"
            className="mt-3 inline-block text-xs font-semibold text-brand-700 underline"
          >
            Open Policy Scenario Lab →
          </Link>
        </Card>
      </div>
    </>
  );
}
