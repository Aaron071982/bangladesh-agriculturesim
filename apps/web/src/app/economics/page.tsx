import type { Metadata } from "next";
import { Suspense } from "react";

import { ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { EconomicsWorkspace } from "@/features/economics/EconomicsWorkspace";
import {
  getCropSummary,
  getEconomicsSummary,
  getPriceForecasts,
  listAdminUnits,
} from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "Economics & finance" };
export const dynamic = "force-dynamic";

export default async function EconomicsPage() {
  const [summaryRes, forecastsRes, cropRes, districtsRes] = await Promise.all([
    getEconomicsSummary(),
    getPriceForecasts(),
    getCropSummary(),
    listAdminUnits({ level: "district", limit: 500 }),
  ]);

  return (
    <>
      <PageHeader
        title="Economics & finance"
        description="Observed WFP district retail & wholesale market prices (63/64 districts; Patuakhali BD1078 NULL), FAOSTAT national producer prices, MKT-03 coarse rice retail forecasts, and transparent Gross Margin & Investment NPV calculators."
      />
      {!summaryRes.ok ? (
        <ErrorNotice failure={summaryRes} what="economics summary" />
      ) : (
        <Suspense
          fallback={
            <div className="rounded-lg border border-slate-200 bg-surface p-6 text-sm text-slate-600">
              Loading economics &amp; finance workspace…
            </div>
          }
        >
          <EconomicsWorkspace
            summary={summaryRes.data.data}
            forecasts={forecastsRes.ok ? forecastsRes.data.data : null}
            cropSummary={cropRes.ok ? cropRes.data.data : null}
            districts={districtsRes.ok ? districtsRes.data.data : []}
          />
        </Suspense>
      )}
    </>
  );
}
