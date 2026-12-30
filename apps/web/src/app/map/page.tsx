import type { Metadata } from "next";
import { Suspense } from "react";

import { Card, PageHeader } from "@/components/ui/Panel";
import { MAP_ENGINES } from "@/features/map/engines";
import { NationalMap } from "@/features/map/NationalMap";

export const metadata: Metadata = { title: "Map workspace" };
export const dynamic = "force-dynamic";

export default function MapWorkspacePage() {
  return (
    <>
      <PageHeader
        title="Map workspace"
        description="Interactive national GIS workbench across 64 districts. Switch 2D (MapLibre) and 3D (CesiumJS), animate 12-year Boro choropleths, inspect DSS-06 early-warning alerts, and pin districts for side-by-side comparison."
      />
      <Suspense fallback={<div className="bd-shimmer h-96 rounded-xl border border-border-warm" />}>
        <NationalMap variant="workspace" />
      </Suspense>
      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <Card title="Map engines & rendering">
          <ul className="space-y-2 text-sm">
            {Object.values(MAP_ENGINES).map((e) => (
              <li key={e.id} className="flex items-center justify-between gap-2">
                <span className="text-ink">{e.label}</span>
                <span className="font-mono text-xs text-ink-muted">
                  {e.available ? "installed" : "planned"}
                </span>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Temporal choropleths & 3D terrain">
          <p className="text-sm leading-relaxed text-ink-muted">
            Select any thematic overlay above the map to scrub or animate{" "}
            <strong className="text-ink">12 crop-years (2012-13 to 2023-24)</strong> across all 64
            districts (Boro yield, production, harvested area, FAO-56 irrigation, SPEI-3 drought,
            and DSS-06 alerts). In 3D mode, Copernicus 30 m DSM preview tiles cover Bandarban CHT
            (2/27 nationwide 1° cells published; remaining 25 cells queued for CDSE credentials).
          </p>
        </Card>
      </div>
    </>
  );
}
