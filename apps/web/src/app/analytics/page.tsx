import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/Panel";
import { AdvancedAnalyticsWorkspace } from "@/features/analytics/AdvancedAnalyticsWorkspace";
import {
  getAnalyticsAlerts,
  getAnalyticsExplain,
  getAnalyticsOptimize,
  getAnalyticsSensitivity,
  getAnalyticsTimeline,
  listAdminUnits,
} from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "Advanced analytics" };
export const dynamic = "force-dynamic";

export default async function AnalyticsPage() {
  const [districtsRes, alertsRes, timelineRes, optRes, sensRes] = await Promise.all([
    listAdminUnits({ level: "district", limit: 100 }),
    getAnalyticsAlerts(),
    getAnalyticsTimeline("rice_boro"),
    getAnalyticsOptimize({ cropCode: "rice_boro", waterBudgetPct: 95, minEquityFloorPct: 80 }),
    getAnalyticsSensitivity({ cropCode: "rice_boro", nSamples: 80, seed: 20261230 }),
  ]);

  const districts = districtsRes.ok ? districtsRes.data.data : [];
  const defaultCode =
    districts.find((d) => d.code === "BD5064")?.code ?? districts[0]?.code ?? null;
  const explainRes = defaultCode ? await getAnalyticsExplain(defaultCode, "rice_boro") : null;

  return (
    <>
      <PageHeader
        title="Advanced analytics & decision support"
        description="Early-warning threshold alerts (DSS-06), non-causal yield driver attribution (DSS-04), multi-year timeline playback (GEO-14), bounded LP resource optimization (SIM-08), and Latin-Hypercube ensemble sensitivity (SIM-09)."
      />
      <AdvancedAnalyticsWorkspace
        districts={districts}
        initialAlerts={alertsRes.ok ? alertsRes.data.data : null}
        initialExplain={explainRes && explainRes.ok ? explainRes.data.data : null}
        initialTimeline={timelineRes.ok ? timelineRes.data.data : null}
        initialOptimize={optRes.ok ? optRes.data.data : null}
        initialSensitivity={sensRes.ok ? sensRes.data.data : null}
        initialSensitivityError={sensRes.ok ? null : sensRes.message}
      />
    </>
  );
}
