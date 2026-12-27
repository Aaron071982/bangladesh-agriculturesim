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
        description="Interactive national administrative map. Switch 2D (MapLibre) and 3D (CesiumJS). Geometry and terrain are served only when a steward has published them for this deployment's audience. 3D without a licensed DEM is an explicit WGS84 ellipsoid, not elevation."
      />
      <Suspense fallback={<div className="flex min-h-72 items-center justify-center text-sm text-slate-600">Loading map…</div>}>
        <NationalMap variant="workspace" />
      </Suspense>
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Card title="Map engines">
          <ul className="space-y-2 text-sm">
            {Object.values(MAP_ENGINES).map((e) => (
              <li key={e.id} className="flex items-center justify-between gap-2">
                <span>{e.label}</span>
                <span className="text-xs text-slate-600">{e.available ? "installed" : "planned"}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Time filter">
          <p className="text-sm text-slate-700">Not available until time-series data is ingested.</p>
        </Card>
      </div>
    </>
  );
}
