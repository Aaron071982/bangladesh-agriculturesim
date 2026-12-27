"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";

import { DemoBadge } from "@/components/ui/Badges";
import { MetricSlot } from "@/features/intelligence/MetricSlot";
import { SourceCitation, UncertaintyNote, UnavailableTranslation } from "@/features/intelligence/SourceCitation";
import type { AdminUnit, SpatialLayerMetadata } from "@/lib/api/schemas";

const LEVEL_LABEL: Record<string, string> = {
  division: "Division",
  district: "District",
  upazila: "Upazila / city corporation",
};

export function DistrictDrawer({
  unit,
  childUnits,
  metadata,
  onClose,
  onSelectChild,
}: {
  unit: AdminUnit | null;
  childUnits: AdminUnit[];
  metadata: SpatialLayerMetadata | null;
  onClose: () => void;
  onSelectChild: (code: string) => void;
}) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const previouslyFocused = useRef<HTMLElement | null>(null);
  const unitCode = unit?.code ?? null;

  useEffect(() => {
    if (!unitCode) return;
    previouslyFocused.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus();
    return () => {
      previouslyFocused.current?.focus();
    };
  }, [unitCode]);

  if (!unit) return null;

  const bbox = unit.bbox;
  const centroid = unit.centroid;

  return (
    <aside
      data-testid="district-drawer"
      aria-labelledby="district-drawer-title"
      className="flex h-full min-h-0 flex-col overflow-auto rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
    >
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <p className="text-xs uppercase tracking-wide text-slate-600">{LEVEL_LABEL[unit.level] ?? unit.level}</p>
          <h2 id="district-drawer-title" className="text-lg font-semibold text-slate-900">
            {unit.name_en}
          </h2>
        </div>
        <button
          ref={closeRef}
          type="button"
          onClick={onClose}
          className="rounded-md border border-slate-300 px-2 py-1 text-sm text-slate-800"
        >
          Close
        </button>
      </div>

      {unit.is_demo && (
        <div className="mb-3">
          <DemoBadge />
        </div>
      )}

      {unit.name_bn ? (
        <p className="mb-3 text-sm" lang="bn">
          {unit.name_bn}
        </p>
      ) : (
        <div className="mb-3">
          <UnavailableTranslation language="Bangla" />
        </div>
      )}

      <dl className="grid grid-cols-1 gap-2 text-sm">
        <div>
          <dt className="text-xs uppercase text-slate-600">Parent division</dt>
          <dd>
            {unit.parent ? (
              <button type="button" className="text-brand-800 underline" onClick={() => onSelectChild(unit.parent!.code)}>
                {unit.parent.name_en} ({unit.parent.code})
              </button>
            ) : (
              "National / no parent"
            )}
          </dd>
        </div>
        <div>
          <dt className="text-xs uppercase text-slate-600">Source-reported identifiers</dt>
          <dd className="font-mono text-xs">
            {unit.codes.length === 0
              ? unit.code
              : unit.codes.map((c) => `${c.system}: ${c.code}${c.is_primary ? " (primary)" : ""}`).join(" · ")}
          </dd>
        </div>
        <div>
          <dt className="text-xs uppercase text-slate-600">Boundary release</dt>
          <dd className="font-mono text-xs">{unit.boundary_version}</dd>
        </div>
        {bbox && (
          <div>
            <dt className="text-xs uppercase text-slate-600">Bounding box (EPSG:4326)</dt>
            <dd className="font-mono text-xs">
              {bbox.map((n) => n.toFixed(4)).join(", ")}
            </dd>
          </div>
        )}
        {centroid && centroid.length >= 2 && (
          <div>
            <dt className="text-xs uppercase text-slate-600">Label point</dt>
            <dd className="font-mono text-xs">
              {centroid[1]!.toFixed(4)}°N, {centroid[0]!.toFixed(4)}°E
            </dd>
          </div>
        )}
        <div>
          <dt className="text-xs uppercase text-slate-600">Geometry</dt>
          <dd>{unit.has_geometry ? "Source geometry stored" : "No geometry stored"}</dd>
        </div>
      </dl>

      <section className="mt-4" aria-labelledby="adm3-children-heading">
        <h3 id="adm3-children-heading" className="mb-2 text-sm font-semibold text-slate-900">
          ADM3 children ({unit.children_count})
        </h3>
        {childUnits.length === 0 ? (
          <p className="text-sm text-slate-600">This unit has no child administrative units in the published release.</p>
        ) : (
          <ul className="max-h-48 space-y-1 overflow-auto">
            {childUnits.map((child) => (
              <li key={child.code}>
                <button
                  type="button"
                  className="w-full rounded-md px-2 py-1 text-left text-sm text-brand-800 underline"
                  onClick={() => onSelectChild(child.code)}
                >
                  {child.name_en}
                  <span className="ml-2 font-mono text-xs text-slate-600">{child.code}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-4" aria-labelledby="provenance-heading">
        <h3 id="provenance-heading" className="mb-2 text-sm font-semibold text-slate-900">
          Boundary provenance
        </h3>
        <SourceCitation
          datasetSlug={metadata?.dataset_slug}
          licenseName={metadata?.license_name}
          attribution={metadata?.attribution}
          governmentCertified={metadata?.government_certified ?? false}
        />
        {metadata?.dataset_slug && (
          <Link className="mt-2 inline-block text-sm text-brand-700 underline" href={`/datasets/${metadata.dataset_slug}`}>
            Open dataset record
          </Link>
        )}
        <p className="mt-2 text-xs text-slate-600">
          License status: {metadata?.license_status ?? "unknown"}. Redistribution: {metadata?.redistribution ?? "unknown"}.
        </p>
        <UncertaintyNote />
      </section>

      <section className="mt-4 space-y-2" aria-label="Data availability">
        <MetricSlot title="Crop production" domain="crop" status="unavailable" />
        <MetricSlot title="Climate and hazards" domain="climate" status="unavailable" />
        <MetricSlot title="Economic indicators" domain="economic" status="unavailable" />
        <MetricSlot title="Policy scenarios" domain="policy" status="unavailable" />
      </section>
    </aside>
  );
}
