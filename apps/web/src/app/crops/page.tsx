import type { Metadata } from "next";

import { PageHeader, PlaceholderPanel } from "@/components/ui/Panel";

export const metadata: Metadata = { title: "Crop intelligence" };

export default function CropsPage() {
  return (
    <>
      <PageHeader
        title="Crop intelligence"
        description="Not implemented. No crop statistics are stored or displayed."
      />
      <div className="grid gap-4 md:grid-cols-2">
        <PlaceholderPanel
          title="Historical crop series"
          plannedPhase="Phase 2"
          description="Area, yield and production by crop, season and district, each value linked to its source dataset and unit."
          requires={[
            "Verified, licensed source (e.g. BBS Yearbook of Agricultural Statistics)",
            "Pilot crop and districts approved (blueprint recommends Boro rice)",
          ]}
        />
        <PlaceholderPanel
          title="Yield forecast"
          plannedPhase="Phase 2"
          description="Baseline and XGBoost forecasts with chronological backtesting, MAE/RMSE and uncertainty bands."
          requires={["Ingested historical series", "Completed model card"]}
        />
      </div>
    </>
  );
}
