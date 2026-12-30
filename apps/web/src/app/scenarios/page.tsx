import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/Panel";
import { ScenarioLabWorkspace } from "@/features/scenarios/ScenarioLabWorkspace";
import {
  getSimulationRun,
  listAdminUnits,
  listCrops,
  listScenarios,
} from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "Policy scenario laboratory" };
export const dynamic = "force-dynamic";

export default async function ScenariosPage() {
  const [cropsRes, districtsRes, scenariosRes] = await Promise.all([
    listCrops(),
    listAdminUnits({ level: "district", limit: 500 }),
    listScenarios(),
  ]);

  const scenarios = scenariosRes.ok ? scenariosRes.data.data : [];
  const latestRunId = scenarios.find((s) => s.latest_run_id != null)?.latest_run_id ?? null;
  const latestRunRes = latestRunId ? await getSimulationRun(latestRunId) : null;

  return (
    <>
      <PageHeader
        title="Policy scenario laboratory"
        description="Reproducible hypothetical policy & climate simulation workbench (SIM-01..07, REPRO-01/02): test rainfall, warming, irrigation efficiency, area, and subsidy levers against real BRRI/BBS, FAO-56, and FAOSTAT Food Balance baselines."
      />
      <Suspense
        fallback={
          <div className="rounded-lg border border-slate-200 bg-surface p-6 text-sm text-slate-600">
            Loading policy simulation laboratory…
          </div>
        }
      >
        <ScenarioLabWorkspace
          crops={cropsRes.ok ? cropsRes.data.data : []}
          districts={districtsRes.ok ? districtsRes.data.data : []}
          initialScenarios={scenarios}
          initialRun={latestRunRes && latestRunRes.ok ? latestRunRes.data.data : null}
        />
      </Suspense>
    </>
  );
}
