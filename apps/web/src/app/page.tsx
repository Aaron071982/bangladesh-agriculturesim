import { Suspense } from "react";

import { DataNatureLegend } from "@/components/ui/Badges";
import { Card, PageHeader, PlaceholderPanel } from "@/components/ui/Panel";
import { CatalogCard, GeographyCard, SystemStatusCard } from "@/features/dashboard/StatusCards";
import { NationalMap } from "@/features/map/NationalMap";
import { getAdminSummary, getReadiness, listDatasets } from "@/lib/api/endpoints";

export const dynamic = "force-dynamic";

export default async function NationalOverviewPage() {
  const [readiness, summary, datasets] = await Promise.all([
    getReadiness(),
    getAdminSummary(),
    listDatasets(),
  ]);

  return (
    <>
      <PageHeader
        title="National overview"
        description="Platform foundation dashboard. Live cards report the state of the platform itself; agricultural panels are placeholders until verified datasets are ingested."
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
        <PlaceholderPanel
          title="Crop production"
          plannedPhase="Phase 2 (crop intelligence)"
          description="Seasonal area, yield and production by district, with source citation per figure."
          requires={["Verified BBS crop statistics", "District boundary crosswalk"]}
        />
        <PlaceholderPanel
          title="Climate & hazards"
          plannedPhase="Phase 4 (environment)"
          description="Rainfall, drought indices, flood exposure and salinity overlays."
          requires={["Licensed climate reanalysis or BMD data", "Hazard layer validation"]}
        />
        <PlaceholderPanel
          title="Food security"
          plannedPhase="a later phase"
          description="Availability, imports, reserves and risk indicators."
          requires={["Verified food balance sources"]}
        />
        <PlaceholderPanel
          title="Scenario comparison"
          plannedPhase="Phase 5 (policy laboratory)"
          description="Baseline vs. hypothetical scenarios with explicit assumptions and uncertainty."
          requires={["Backtested baseline model", "Documented response functions"]}
        />
      </div>
    </>
  );
}
