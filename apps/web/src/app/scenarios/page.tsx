import type { Metadata } from "next";

import { DataNatureBadge } from "@/components/ui/Badges";
import { PageHeader, PlaceholderPanel } from "@/components/ui/Panel";

export const metadata: Metadata = { title: "Scenario lab" };

export default function ScenariosPage() {
  return (
    <>
      <PageHeader
        title="Scenario lab"
        description="Not implemented. No scenario has been run and no policy effect is estimated."
      />
      <p className="mb-4 flex items-center gap-2 text-sm text-slate-700">
        All outputs from this module will be labelled <DataNatureBadge nature="scenario" /> and
        list their assumptions. Policy effects are not causal unless supported by cited evidence.
      </p>
      <PlaceholderPanel
        title="Baseline vs. scenario comparison"
        plannedPhase="Phase 5"
        description="Select district, crop and year; adjust rainfall or irrigation assumptions; compare against the baseline with uncertainty intervals."
        requires={["Backtested baseline model", "Validated response functions", "Run reproducibility metadata"]}
      />
    </>
  );
}
