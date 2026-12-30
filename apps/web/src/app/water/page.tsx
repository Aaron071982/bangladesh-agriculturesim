import type { Metadata } from "next";
import { Suspense } from "react";

import { ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { WaterSoilWorkspace } from "@/features/water/WaterSoilWorkspace";
import { getWaterSummary, listAdminUnits } from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "Water, climate & soil" };
export const dynamic = "force-dynamic";

export default async function WaterPage() {
  const [summaryRes, districtsRes] = await Promise.all([
    getWaterSummary(),
    listAdminUnits({ level: "district", limit: 500 }),
  ]);

  return (
    <>
      <PageHeader
        title="Water, climate & soil"
        description="District FAO-56 Penman-Monteith crop water & seasonal irrigation demand (WATER-01..03), 30-year baseline SPI-3/SPEI-3 drought & heat stress (ENV-03/04), FAO EVE satellite flood exposure (ENV-02), and ISRIC SoilGrids 2.0 topsoil with explicit SRDI salinity & BWDB gauge gap disclosures."
      />
      {!summaryRes.ok ? (
        <ErrorNotice failure={summaryRes} what="water and environment summary" />
      ) : (
        <Suspense
          fallback={
            <div className="rounded-lg border border-slate-200 bg-surface p-6 text-sm text-slate-600">
              Loading water, climate &amp; soil workspace…
            </div>
          }
        >
          <WaterSoilWorkspace
            summary={summaryRes.data.data}
            districts={districtsRes.ok ? districtsRes.data.data : []}
          />
        </Suspense>
      )}
    </>
  );
}
