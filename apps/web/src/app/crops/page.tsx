import type { Metadata } from "next";
import { Suspense } from "react";

import { ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { CropWorkspace } from "@/features/crops/CropWorkspace";
import {
  getCropSummary,
  listAdminUnits,
  listCrops,
  listForecastModels,
} from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "Crop intelligence" };
export const dynamic = "force-dynamic";

export default async function CropsPage() {
  const [cropsRes, summaryRes, modelsRes, districtsRes] = await Promise.all([
    listCrops(),
    getCropSummary(),
    listForecastModels(),
    listAdminUnits({ level: "district", limit: 500 }),
  ]);

  return (
    <>
      <PageHeader
        title="Crop intelligence"
        description="Official BRRI/BBS district rice series (2012-13 to 2023-24), NASA POWER agroclimatology (estimated), FAOSTAT reconciliation (CROP-05), and chronologically backtested Boro forecasts with uncertainty intervals."
      />
      {!cropsRes.ok ? (
        <ErrorNotice failure={cropsRes} what="crop catalog" />
      ) : (
        <Suspense
          fallback={
            <div className="rounded-lg border border-slate-200 bg-surface p-6 text-sm text-slate-600">
              Loading crop intelligence workspace…
            </div>
          }
        >
          <CropWorkspace
            crops={cropsRes.data.data}
            summary={summaryRes.ok ? summaryRes.data.data : null}
            models={modelsRes.ok ? modelsRes.data.data : []}
            districts={districtsRes.ok ? districtsRes.data.data : []}
          />
        </Suspense>
      )}
    </>
  );
}
