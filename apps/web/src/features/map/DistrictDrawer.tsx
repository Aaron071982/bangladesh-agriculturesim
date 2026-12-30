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
  isPinnedForCompare = false,
  onToggleCompare,
}: {
  unit: AdminUnit | null;
  childUnits: AdminUnit[];
  metadata: SpatialLayerMetadata | null;
  onClose: () => void;
  onSelectChild: (code: string) => void;
  isPinnedForCompare?: boolean;
  onToggleCompare?: (unit: AdminUnit) => void;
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
      className="bd-card bd-drawer-enter flex h-full min-h-0 flex-col overflow-auto rounded-xl p-4"
    >
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <h2 id="district-drawer-title" className="font-display text-lg font-semibold text-ink">
            {unit.name_en}
          </h2>
          <p className="mt-0.5 text-xs font-medium text-ink-muted">
            {LEVEL_LABEL[unit.level] ?? unit.level} · <span className="font-mono">{unit.code}</span>
          </p>
        </div>
        <button
          ref={closeRef}
          type="button"
          onClick={onClose}
          className="rounded-md border border-border-warm bg-surface-inset px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-canvas"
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
        <p className="mb-3 text-sm font-medium text-ink" lang="bn">
          {unit.name_bn}
        </p>
      ) : (
        <div className="mb-3">
          <UnavailableTranslation language="Bangla" />
        </div>
      )}

      {unit.level === "district" && (
        <div className="mb-4 flex flex-wrap gap-1.5">
          {onToggleCompare && (
            <button
              type="button"
              data-testid="pin-compare-button"
              onClick={() => onToggleCompare(unit)}
              className={`rounded-md px-2.5 py-1 text-xs font-semibold transition-colors ${
                isPinnedForCompare
                  ? "bg-gold-600 text-surface-raised hover:bg-gold-800"
                  : "border border-brand-700/40 bg-brand-50 text-brand-900 hover:bg-brand-100"
              }`}
            >
              {isPinnedForCompare ? "Pinned for compare ✓" : "+ Pin to compare"}
            </button>
          )}
          <Link
            href={`/crops?unit=${encodeURIComponent(unit.code)}`}
            className="rounded-md bg-brand-800 px-2.5 py-1 text-xs font-semibold text-surface-raised transition-colors hover:bg-brand-700"
          >
            {t("openCrops")}
          </Link>
          <Link
            href={`/water?unit=${encodeURIComponent(unit.code)}`}
            className="rounded-md border border-border-warm bg-surface-inset px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-canvas"
          >
            Water &amp; soil
          </Link>
          <Link
            href={`/scenarios?unit=${encodeURIComponent(unit.code)}`}
            className="rounded-md border border-border-warm bg-surface-inset px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-canvas"
          >
            Simulate
          </Link>
          <Link
            href={`/analytics?unit=${encodeURIComponent(unit.code)}`}
            className="rounded-md border border-border-warm bg-surface-inset px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-canvas"
          >
            Drivers
          </Link>
          <Link
            href={`/reports/district/${encodeURIComponent(unit.code)}`}
            className="rounded-md border border-border-warm bg-surface px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-surface-inset"
          >
            {t("exportPdf")}
          </Link>
          <a
            href={`/api/v1/reports/district/${encodeURIComponent(unit.code)}/markdown`}
            download={`bdtwin-district-${unit.code}.md`}
            className="rounded-md border border-border-warm bg-surface px-2.5 py-1 text-xs font-medium text-ink-muted transition-colors hover:bg-surface-inset"
          >
            .md
          </a>
        </div>
      )}

      {report && report.crop_latest.length > 0 && (
        <section className="mb-4 rounded-lg border border-brand-600/25 bg-brand-50/75 p-3 text-xs">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 className="font-semibold text-ink">
              Rice production ({report.latest_crop_year})
            </h3>
            <DataNatureBadge nature="observed" />
          </div>
          <ul className="space-y-1 font-mono text-[11px] text-ink">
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
          <p className="mt-1.5 text-[10px] text-ink-muted">
            Source: BRRI / BBS Yearbooks (milled rice).
          </p>
        </section>
      )}

      {report?.climate_summary && (
        <section className="mb-4 rounded-lg border border-border-warm bg-surface-inset/70 p-3 text-xs">
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <h3 className="font-semibold text-ink">Climate (2012-2025)</h3>
            <DataNatureBadge nature="estimated" />
          </div>
          <p className="font-mono text-[11px] text-ink">
            Rain:{" "}
            {report.climate_summary.mean_annual_precip_mm !== null
              ? `${Math.round(report.climate_summary.mean_annual_precip_mm)} mm/yr`
              : "NULL"}{" "}
            · Mean T:{" "}
            {report.climate_summary.mean_temp_c !== null
              ? `${report.climate_summary.mean_temp_c.toFixed(1)} °C`
              : "NULL"}
          </p>
          <p className="mt-1 text-[10px] text-ink-muted">
            Source: NASA POWER (estimated reanalysis; not BMD gauges).
          </p>
        </section>
      )}

      <dl className="grid grid-cols-1 gap-2 text-sm">
        <div>
          <dt className="text-xs font-medium text-ink-muted">Parent division</dt>
          <dd>
            {unit.parent ? (
              <button
                type="button"
                className="font-medium text-brand-800 underline underline-offset-2 hover:text-brand-600"
                onClick={() => onSelectChild(unit.parent!.code)}
              >
                {unit.parent.name_en} ({unit.parent.code})
              </button>
            ) : (
              "National / no parent"
            )}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-ink-muted">Source-reported identifiers</dt>
          <dd className="font-mono text-xs text-ink">
            {unit.codes.length === 0
              ? unit.code
              : unit.codes.map((c) => `${c.system}: ${c.code}${c.is_primary ? " (primary)" : ""}`).join(" · ")}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-ink-muted">Boundary release</dt>
          <dd className="font-mono text-xs text-ink">{unit.boundary_version}</dd>
        </div>
        {bbox && (
          <div>
            <dt className="text-xs font-medium text-ink-muted">Bounding box (EPSG:4326)</dt>
            <dd className="font-mono text-xs text-ink">
              {bbox.map((n) => n.toFixed(4)).join(", ")}
            </dd>
          </div>
        )}
        {centroid && centroid.length >= 2 && (
          <div>
            <dt className="text-xs font-medium text-ink-muted">Label point</dt>
            <dd className="font-mono text-xs text-ink">
              {centroid[1]!.toFixed(4)}°N, {centroid[0]!.toFixed(4)}°E
            </dd>
          </div>
        )}
        <div>
          <dt className="text-xs font-medium text-ink-muted">Geometry</dt>
          <dd className="text-ink">{unit.has_geometry ? "Source geometry stored" : "No geometry stored"}</dd>
        </div>
      </dl>

      <section className="mt-4" aria-labelledby="adm3-children-heading">
        <h3 id="adm3-children-heading" className="mb-2 text-sm font-semibold text-ink">
          ADM3 children ({unit.children_count})
        </h3>
        {childUnits.length === 0 ? (
          <p className="text-sm text-ink-muted">This unit has no child administrative units in the published release.</p>
        ) : (
          <ul className="max-h-48 space-y-1 overflow-auto">
            {childUnits.map((child) => (
              <li key={child.code}>
                <button
                  type="button"
                  className="w-full rounded-md px-2 py-1 text-left text-sm text-brand-800 underline underline-offset-2 transition-colors hover:bg-surface-inset"
                  onClick={() => onSelectChild(child.code)}
                >
                  {child.name_en}
                  <span className="ml-2 font-mono text-xs text-ink-muted">{child.code}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-4" aria-labelledby="provenance-heading">
        <h3 id="provenance-heading" className="mb-2 text-sm font-semibold text-ink">
          Boundary provenance
        </h3>
        <SourceCitation
          datasetSlug={metadata?.dataset_slug}
          licenseName={metadata?.license_name}
          attribution={metadata?.attribution}
          governmentCertified={metadata?.government_certified ?? false}
        />
        {metadata?.dataset_slug && (
          <Link
            className="mt-2 inline-block text-sm font-medium text-brand-700 underline underline-offset-2"
            href={`/datasets/${metadata.dataset_slug}`}
          >
            Open dataset record
          </Link>
        )}
        <p className="mt-2 text-xs text-ink-muted">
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
