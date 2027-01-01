"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { Button } from "@astryxdesign/core/Button";

import { AstryxTheme } from "@/components/ui/AstryxTheme";
import { DemoBadge } from "@/components/ui/Badges";
import { SourceCitation, UnavailableTranslation } from "@/features/intelligence/SourceCitation";
import type { AdminUnit, SpatialLayerMetadata } from "@/lib/api/schemas";
import { useLocale, type MessageKey } from "@/lib/i18n/LocaleContext";

import { formatValue } from "../format";
import { useUnitProfile } from "../hooks/useUnitProfile";
import { MAX_PINS } from "../map-state";
import { ProfileTabs } from "./ProfileTabs";

const LEVELS: Record<string, MessageKey> = {
  division: "mapLevelDivision",
  district: "mapLevelDistrict",
  upazila: "mapLevelUpazila",
};
const linkButton =
  "rounded-md border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-50";

/** Everything known about the selected unit: beside the map on wide screens, a sheet below it on others. */
export function ProfilePanel({
  unit,
  parentNameBn = null,
  childUnits,
  metadata,
  boundaryVersion,
  onClose,
  onSelect,
  compare,
}: {
  unit: AdminUnit;
  /** Units only refer to their parent in English. */
  parentNameBn?: string | null;
  childUnits: AdminUnit[];
  metadata: SpatialLayerMetadata | null;
  boundaryVersion: string | null;
  onClose: () => void;
  onSelect: (code: string) => void;
  /** Adds the unit to the comparison, or takes it out. */
  compare?: { isPinned: boolean; isFull: boolean; onToggle: () => void };
}) {
  const { t, locale, formatPlaceName } = useLocale();
  const closeRef = useRef<HTMLButtonElement>(null);
  const hasProfile = unit.level === "district" || unit.level === "upazila";
  const profile = useUnitProfile(hasProfile ? unit.code : null, boundaryVersion);

  useEffect(() => {
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    // Scroll no further than needed, so that the map stays in view.
    closeRef.current?.focus({ preventScroll: true });
    closeRef.current?.scrollIntoView?.({ block: "nearest" });
    return () => before?.focus({ preventScroll: true });
  }, [unit.code]);

  const name = formatPlaceName(unit.name_en, unit.name_bn).label;
  const otherName = locale === "bn" ? unit.name_en : unit.name_bn;

  const overview = (
    <>
      {unit.level === "district" && (
        <div className="flex flex-wrap gap-1.5">
          <Link
            href={`/crops?unit=${encodeURIComponent(unit.code)}`}
            className="rounded-md bg-brand-700 px-2.5 py-1 text-xs font-semibold text-white hover:bg-brand-800"
          >
            {t("openCrops")}
          </Link>
          <Link href={`/reports/district/${encodeURIComponent(unit.code)}?bv=${encodeURIComponent(unit.boundary_version)}`} className={linkButton}>
            {t("exportPdf")}
          </Link>
          <a
            href={`/api/v1/reports/district/${encodeURIComponent(unit.code)}/markdown?boundary_version=${encodeURIComponent(unit.boundary_version)}`}
            download={`bdtwin-district-${unit.code}.md`}
            className={linkButton}
          >
            .md
          </a>
        </div>
      )}
      <section className="space-y-2">
        <h3 className="text-sm font-semibold text-slate-900">{t("profileIdentity")}</h3>
        <dl className="divide-y divide-slate-100 text-sm">
          {unit.parent && (
            <Fact term={t(LEVELS[unit.parent.level] ?? "mapLevel")}>
              <button
                type="button"
                className="text-brand-800 underline"
                onClick={() => onSelect(unit.parent!.code)}
              >
                {formatPlaceName(unit.parent.name_en, parentNameBn).label}
              </button>
            </Fact>
          )}
          <Fact term={t("profileCodes")}>
            {unit.codes.length
              ? unit.codes.map((c) => `${c.system}: ${c.code}`).join(" · ")
              : unit.code}
          </Fact>
          <Fact term={t("profileBoundary")}>{unit.boundary_version}</Fact>
          {unit.centroid && unit.centroid.length >= 2 && (
            <Fact term={t("profileLabelPoint")}>
              {unit.centroid[1]!.toFixed(4)}°N, {unit.centroid[0]!.toFixed(4)}°E
            </Fact>
          )}
        </dl>
      </section>
    </>
  );

  const children = childUnits.length > 0 && (
    <section className="space-y-1">
      <h3 className="text-sm font-semibold text-slate-900">
        {t(unit.level === "division" ? "profileDistricts" : "profileUpazilas", {
          count: formatValue(childUnits.length, locale),
        })}
      </h3>
      <ul className="grid grid-cols-2 gap-x-3">
        {childUnits.map((child) => (
          <li key={child.code}>
            <button
              type="button"
              className="min-h-8 py-1 text-left text-sm text-brand-800 underline"
              onClick={() => onSelect(child.code)}
            >
              {formatPlaceName(child.name_en, child.name_bn).label}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );

  const provenance = (
    <SourceCitation
      datasetSlug={metadata?.dataset_slug}
      licenseName={metadata?.license_name}
      attribution={metadata?.attribution}
      governmentCertified={metadata?.government_certified ?? false}
    />
  );

  return (
    <AstryxTheme>
      <aside
        data-testid="district-drawer"
        aria-labelledby="profile-title"
        className="overflow-y-auto overscroll-contain border border-slate-200 bg-white p-4 max-xl:fixed max-xl:inset-x-0 max-xl:bottom-0 max-xl:z-20 max-xl:h-[55dvh] max-xl:rounded-t-lg max-xl:shadow-[0_-4px_16px_rgb(15_23_42/0.18)] xl:max-h-[85dvh] xl:rounded-lg xl:shadow-sm"
      >
        <div className="mb-3 flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="text-sm text-slate-600">
              {t(LEVELS[unit.level] ?? "mapLevel")} · <span className="tabular-nums">{unit.code}</span>
            </p>
            <h2 id="profile-title" className="text-lg font-semibold text-slate-900">
              {name}
            </h2>
            {unit.name_bn ? (
              otherName !== name && (
                <p className="text-sm text-slate-700" lang={locale === "bn" ? "en" : "bn"}>
                  {otherName}
                </p>
              )
            ) : (
              <UnavailableTranslation language="Bangla" />
            )}
          </div>
          <div className="flex shrink-0 gap-1.5">
            {compare && hasProfile && (
              <Button
                size="sm"
                label={t(compare.isPinned ? "compareStop" : "compareAdd")}
                onClick={compare.onToggle}
              />
            )}
            <Button ref={closeRef} size="sm" label={t("profileClose")} onClick={onClose} className="scroll-mt-24" />
          </div>
        </div>
        {compare?.isFull && (
          <p role="status" className="mb-3 text-sm text-slate-700">
            {t("compareFull", { max: formatValue(MAX_PINS, locale) })}
          </p>
        )}
        {unit.is_demo && (
          <div className="mb-3">
            <DemoBadge />
          </div>
        )}
        {hasProfile ? (
          <ProfileTabs
            key={unit.code}
            profile={profile.data}
            overview={
              <>
                {overview}
                {children}
              </>
            }
            provenance={provenance}
            status={
              profile.error ? (
                <p role="alert" className="text-sm text-red-800">
                  {t(profile.data ? "mapRefreshFailed" : "profileFailed", { message: profile.error })}
                </p>
              ) : (
                profile.status === "loading" && (
                  <p role="status" className="text-sm text-slate-600">
                    {t("profileLoading")}
                  </p>
                )
              )
            }
          />
        ) : (
          <div className="space-y-6">
            <p className="text-sm text-slate-700">{t("profileDivision")}</p>
            {overview}
            {children}
            {provenance}
          </div>
        )}
      </aside>
    </AstryxTheme>
  );
}

function Fact({ term, children }: { term: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 py-1.5">
      <dt className="text-slate-700">{term}</dt>
      <dd className="text-slate-900">{children}</dd>
    </div>
  );
}
