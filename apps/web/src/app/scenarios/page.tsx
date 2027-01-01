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

export default async function ScenariosPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const wanted = Number((await searchParams).run);
  const wantedRunId = Number.isInteger(wanted) && wanted > 0 ? wanted : null;
  const [cropsRes, districtsRes, scenariosRes] = await Promise.all([
    listCrops(),
    listAdminUnits({ level: "district", limit: 500 }),
    listScenarios(),
  ]);

  const scenarios = scenariosRes.ok ? scenariosRes.data.data : [];
  const latestRunId = scenarios.find((s) => s.latest_run_id != null)?.latest_run_id ?? null;
  const runId = wantedRunId ?? latestRunId;
  const runRes = runId ? await getSimulationRun(runId) : null;

  return (
    <>
      <PageHeader
        title="Policy scenario laboratory"
        description="Reproducible hypothetical policy & climate simulation workbench (SIM-01..07, REPRO-01/02): test rainfall, warming, irrigation efficiency, area, and subsidy levers against real BRRI/BBS, FAO-56, and FAOSTAT Food Balance baselines."
      />
      <Suspense
        fallback={
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-600">
            Loading policy simulation laboratory…
          </div>
        }
      >
        <ScenarioLabWorkspace
          crops={cropsRes.ok ? cropsRes.data.data : []}
          districts={districtsRes.ok ? districtsRes.data.data : []}
          initialScenarios={scenarios}
          // Another `?run=` is another page, not a change to this one.
          key={wantedRunId ?? "latest"}
          initialRun={runRes?.ok ? runRes.data.data : null}
          initialError={wantedRunId && runRes && !runRes.ok ? runRes.message : null}
        />
      </Suspense>
    </>
  );
}
