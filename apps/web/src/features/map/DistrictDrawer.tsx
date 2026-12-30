"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";

import { DataNatureBadge, DemoBadge } from "@/components/ui/Badges";
import { MetricSlot } from "@/features/intelligence/MetricSlot";
import { SourceCitation, UncertaintyNote, UnavailableTranslation } from "@/features/intelligence/SourceCitation";
import { browserGet } from "@/lib/api/browser";
import {
  districtReportSchema,
  envelope,
  type AdminUnit,
  type DistrictReport,
  type SpatialLayerMetadata,
} from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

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
  const { t } = useLocale();
  const closeRef = useRef<HTMLButtonElement>(null);
  const previouslyFocused = useRef<HTMLElement | null>(null);
  const unitCode = unit?.code ?? null;
  const unitLevel = unit?.level ?? null;

  const [reportState, setReportState] = useState<{ code: string; report: DistrictReport | null }>({
    code: "",
    report: null,
  });

  useEffect(() => {
    if (!unitCode) return;
    previouslyFocused.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus();
    return () => {
      previouslyFocused.current?.focus();
    };
  }, [unitCode]);

  useEffect(() => {
    if (!unitCode || unitLevel !== "district") return;
    let cancelled = false;
    void browserGet(
      `/reports/district/${encodeURIComponent(unitCode)}`,
      envelope(districtReportSchema),
    ).then((res) => {
      if (cancelled) return;
      setReportState({ code: unitCode, report: res.ok ? res.data.data : null });
    });
    return () => {
      cancelled = true;
    };
  }, [unitCode, unitLevel]);

  if (!unit) return null;

  const report = reportState.code === unit.code ? reportState.report : null;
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
        <p className="mb-3 text-sm font-medium text-slate-800" lang="bn">
          {unit.name_bn}
        </p>
      ) : (
        <div className="mb-3">
          <UnavailableTranslation language="Bangla" />
        </div>
      )}

      {unit.level === "district" && (
        <div className="mb-4 flex flex-wrap gap-1.5">
          <Link
            href={`/crops?unit=${encodeURIComponent(unit.code)}`}
            className="rounded-md bg-brand-700 px-2.5 py-1 text-xs font-semibold text-white hover:bg-brand-800"
          >
            {t("openCrops")}
          </Link>
          <Link
            href={`/reports/district/${encodeURIComponent(unit.code)}`}
            className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-50"
          >
            {t("exportPdf")}
          </Link>
          <a
            href={`/api/v1/reports/district/${encodeURIComponent(unit.code)}/markdown`}
            download={`bdtwin-district-${unit.code}.md`}
            className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            .md
          </a>
        </div>
      )}

      {report && report.crop_latest.length > 0 && (
        <section className="mb-4 rounded-md border border-emerald-200 bg-emerald-50/50 p-3 text-xs">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 className="font-semibold text-slate-900">
              Rice production ({report.latest_crop_year})
            </h3>
            <DataNatureBadge nature="observed" />
          </div>
          <ul className="space-y-1 font-mono text-[11px] text-slate-800">
            {report.crop_latest.map((c) => (
              <li key={c.crop_code} className="flex justify-between gap-2">
                <span className="font-sans font-medium">{c.crop_name_en}</span>
                <span>
                  {c.yield_t_ha !== null ? `${c.yield_t_ha.toFixed(2)} t/ha` : "NULL"} ·{" "}
                  {c.production_mt !== null ? `${Math.round(c.production_mt).toLocaleString()} t` : "NULL"}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-1.5 text-[10px] text-slate-600">
            Source: BRRI / BBS Yearbooks (milled rice).
          </p>
        </section>
      )}

      {report?.climate_summary && (
        <section className="mb-4 rounded-md border border-sky-200 bg-sky-50/50 p-3 text-xs">
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <h3 className="font-semibold text-slate-900">Climate (2012-2025)</h3>
            <DataNatureBadge nature="estimated" />
          </div>
          <p className="font-mono text-[11px] text-slate-800">
            Rain:{" "}
            {report.climate_summary.mean_annual_precip_mm !== null
              ? `${Math.round(report.climate_summary.mean_annual_precip_mm)} mm/yr`
              : "NULL"}{" "}
            · Mean T:{" "}
            {report.climate_summary.mean_temp_c !== null
              ? `${report.climate_summary.mean_temp_c.toFixed(1)} °C`
              : "NULL"}
          </p>
          <p className="mt-1 text-[10px] text-slate-600">
            Source: NASA POWER (estimated reanalysis; not BMD gauges).
          </p>
        </section>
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
        {!report?.crop_latest.length && (
          <MetricSlot title="Crop production" domain="crop" status="unavailable" />
        )}
        {!report?.climate_summary && (
          <MetricSlot title="Climate and hazards" domain="climate" status="unavailable" />
        )}
        <MetricSlot title="Economic indicators" domain="economic" status="unavailable" />
        <MetricSlot title="Policy scenarios" domain="policy" status="unavailable" />
      </section>
    </aside>
  );
}
