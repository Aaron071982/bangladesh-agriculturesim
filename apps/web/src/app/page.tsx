import Link from "next/link";
import { Suspense } from "react";

import { DataNatureBadge, DataNatureLegend } from "@/components/ui/Badges";
import { Card, PageHeader, PlaceholderPanel } from "@/components/ui/Panel";
import { CatalogCard, GeographyCard, SystemStatusCard } from "@/features/dashboard/StatusCards";
import { NationalMap } from "@/features/map/NationalMap";
import {
  getAdminSummary,
  getCropSummary,
  getReadiness,
  listDatasets,
  listForecastModels,
} from "@/lib/api/endpoints";

export const dynamic = "force-dynamic";

export default async function NationalOverviewPage() {
  const [readiness, summary, datasets, cropSummary, models] = await Promise.all([
    getReadiness(),
    getAdminSummary(),
    listDatasets(),
    getCropSummary(),
    listForecastModels(),
  ]);

  const liveCrop = cropSummary.ok && cropSummary.data.data.national_totals_by_crop.length > 0
    ? cropSummary.data.data
    : null;
  const liveModels = models.ok ? models.data.data : [];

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

        <PlaceholderPanel
          title="Food security"
          plannedPhase="Phase 4/6 (economics & balance)"
          description="Availability, market prices, imports, reserves and risk indicators."
          requires={["WFP food prices & food balance sheet ingestion"]}
        />
        <PlaceholderPanel
          title="Scenario comparison"
          plannedPhase="Phase 6 (policy laboratory)"
          description="Baseline vs. hypothetical scenarios with explicit assumptions and uncertainty."
          requires={["Async scenario worker", "Documented response functions"]}
        />
      </div>
    </>
  );
}
