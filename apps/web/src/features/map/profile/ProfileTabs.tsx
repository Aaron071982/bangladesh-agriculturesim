"use client";

import { useId, useState, type ReactNode } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Tab, TabList } from "@astryxdesign/core/TabList";

import { StatusBadge } from "@/components/ui/Badges";
import type { DistrictSections, ProfileSection, ProfileSource, UnitProfile } from "@/lib/api/schemas";
import { useLocale, type MessageKey } from "@/lib/i18n/LocaleContext";

import { formatPeriod } from "../format";
import { Provenance, SourcedValues } from "./SourcedValue";

// ECharts is large, and most visits to the map never open these.
const LandCoverBar = dynamic(() => import("./LandCoverBar"), { ssr: false });
const CropTrend = dynamic(() => import("./CropTrend"), { ssr: false });

const TABS = [
  ["overview", "profileOverview"],
  ["landscape", "profileLandscape"],
  ["crops", "profileCrops"],
  ["climate", "profileClimateWater"],
  ["markets", "profileMarkets"],
  ["simulations", "profileSimulations"],
  ["sources", "profileSources"],
] as const;
type TabId = (typeof TABS)[number][0];

const SEVERITY = {
  critical: ["error", "severityCritical"],
  warning: ["warn", "severityWarning"],
  advisory: ["neutral", "severityAdvisory"],
} as const;

function Section({
  title,
  section,
  sources,
}: {
  title?: string;
  section: ProfileSection;
  sources: ProfileSource[];
}) {
  return (
    <section className="space-y-2">
      {title && <h3 className="text-sm font-semibold text-slate-900">{title}</h3>}
      {section.null_reason && <p className="text-sm text-slate-600">{section.null_reason}</p>}
      <SourcedValues items={section.items} sources={sources} />
    </section>
  );
}

function Alerts({ alerts }: { alerts: DistrictSections["alerts"] }) {
  const { t, locale } = useLocale();
  return (
    <section className="space-y-2">
      <h3 className="text-sm font-semibold text-slate-900">{t("profileAlerts")}</h3>
      {alerts.items.length === 0 && (
        <p className="text-sm text-slate-600">{alerts.null_reason ?? t("profileNoAlerts")}</p>
      )}
      <ul className="space-y-2">
        {alerts.items.map((alert) => {
          const [tone, label] = SEVERITY[alert.severity];
          return (
            <li key={alert.alert_id} className="text-sm text-slate-700">
              <StatusBadge tone={tone}>{t(label)}</StatusBadge>{" "}
              <span className="text-xs text-slate-600">{formatPeriod(alert.period_label, locale)}</span>
              <p>{alert.summary}</p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Simulations({ simulations }: { simulations: DistrictSections["simulations"] }) {
  const { t, locale } = useLocale();
  if (!simulations.runs.length) {
    return <p className="text-sm text-slate-600">{simulations.null_reason ?? t("profileNoRuns")}</p>;
  }
  return (
    <ul className="divide-y divide-slate-100">
      {simulations.runs.map((run) => (
        <li key={run.run_id} className="py-2 text-sm">
          <Link href={`/scenarios?run=${run.run_id}`} className="font-medium text-brand-800 underline">
            {run.scenario_name}
          </Link>
          <p className="text-xs text-slate-600">
            {t("profileRunDetail", { period: formatPeriod(run.target_period, locale, "crops"), run: run.run_id })}
          </p>
        </li>
      ))}
    </ul>
  );
}

function Sources({ sources }: { sources: ProfileSource[] }) {
  const { t } = useLocale();
  if (!sources.length) return <p className="text-sm text-slate-600">{t("profileSourceUnknown")}</p>;
  return (
    <ul className="divide-y divide-slate-100">
      {sources.map((s) => (
        <li key={s.dataset_slug} className="space-y-1 py-3 text-sm">
          <Link
            href={`/datasets/${encodeURIComponent(s.dataset_slug)}`}
            className="font-medium text-brand-800 underline"
          >
            {s.title}
          </Link>
          {s.citation && <p className="text-xs text-slate-700">{s.citation}</p>}
          <p className="text-xs text-slate-600">
            {s.license_name}
            {s.source_url && /^https?:\/\//.test(s.source_url) && (
              <>
                {" · "}
                <a href={s.source_url} target="_blank" rel="noopener noreferrer" className="underline">
                  {t("profileOriginal")}
                </a>
              </>
            )}
          </p>
        </li>
      ))}
    </ul>
  );
}

function Landscape({ section, sources }: { section: ProfileSection; sources: ProfileSource[] }) {
  const { t } = useLocale();
  const cover = section.items.filter((i) => i.id.startsWith("lc_"));
  const heights = section.items.filter((i) => i.id.startsWith("elevation_"));
  const type = section.items.filter((i) => i.id === "landscape_type");
  const rest = section.items.filter((i) => ![...cover, ...heights, ...type].includes(i));
  const coverHeld = cover.some((i) => i.value !== null);
  return (
    <div className="space-y-6">
      {section.null_reason && <p className="text-sm text-slate-600">{section.null_reason}</p>}
      <SourcedValues items={type} sources={sources} />
      {cover.length > 0 && (
        <section className="space-y-2">
          <h3 className="text-sm font-semibold text-slate-900">{t("profileLandCover")}</h3>
          {coverHeld ? (
            <>
              <LandCoverBar items={cover} />
              <Provenance item={cover[0]!} sources={sources} />
            </>
          ) : (
            <SourcedValues items={cover} sources={sources} />
          )}
        </section>
      )}
      {rest.length > 0 && <Section title={t("profileRivers")} section={{ items: rest, series: [], null_reason: null }} sources={sources} />}
      {heights.length > 0 && (
        <Section title={t("profileHeights")} section={{ items: heights, series: [], null_reason: null }} sources={sources} />
      )}
    </div>
  );
}

/** The tabs of a district or upazila. `overview` is the identity part, which needs no profile. */
export function ProfileTabs({
  profile,
  overview,
  provenance,
  status,
}: {
  profile: UnitProfile | null;
  overview: ReactNode;
  provenance: ReactNode;
  /** Shown instead of figures while there is no profile. */
  status: ReactNode;
}) {
  const { t, formatPlaceName } = useLocale();
  const [tab, setTab] = useState<TabId>("overview");
  const id = useId();

  const sources = profile?.sources ?? [];
  const parent = profile?.parent_district;
  /** A unit's own figures, then those of its district in a block that says so. */
  const byDistrict = (render: (sections: DistrictSections) => ReactNode) =>
    profile && (
      <>
        {render(profile)}
        {parent && <DistrictBlock name={formatPlaceName(parent.name_en, parent.name_bn).label}>{render(parent.sections)}</DistrictBlock>}
      </>
    );
  const part = (
    s: DistrictSections,
    key: "crops" | "climate" | "drought_heat" | "flood" | "soil" | "prices",
    title?: MessageKey,
  ) => <Section title={title && t(title)} section={s[key]} sources={sources} />;

  const content: Record<TabId, () => ReactNode> = {
    overview: () => (
      <>
        {overview}
        {profile && <SourcedValues items={[profile.identity.area]} sources={sources} />}
        {byDistrict((s) => (
          <Alerts alerts={s.alerts} />
        ))}
      </>
    ),
    landscape: () => profile && <Landscape section={profile.landscape} sources={sources} />,
    crops: () =>
      byDistrict((s) => (
        <>
          {part(s, "crops")}
          <CropTrend series={s.crops.series ?? []} />
        </>
      )),
    climate: () =>
      byDistrict((s) =>
        // An upazila has one reason for all four; say it once.
        profile?.parent_district && s === profile ? (
          part(s, "climate")
        ) : (
          <>
            {part(s, "climate", "profileClimate")}
            {part(s, "drought_heat", "profileDroughtHeat")}
            {part(s, "flood", "profileFlood")}
            {part(s, "soil", "profileSoil")}
          </>
        ),
      ),
    markets: () => byDistrict((s) => part(s, "prices")),
    simulations: () => byDistrict((s) => <Simulations simulations={s.simulations} />),
    sources: () => (
      <>
        {profile && <Sources sources={sources} />}
        {provenance}
      </>
    ),
  };

  return (
    <>
      <TabList
        role="tablist"
        aria-label={t("profileTabs")}
        size="sm"
        hasDivider
        value={tab}
        onChange={(next) => setTab(next as TabId)}
      >
        {TABS.map(([value, label]) => (
          <Tab key={value} id={`${id}-${value}`} value={value} label={t(label)} panelId={`${id}-panel`} />
        ))}
      </TabList>
      <div id={`${id}-panel`} role="tabpanel" aria-labelledby={`${id}-${tab}`} tabIndex={0} className="space-y-6 pt-4">
        {content[tab]()}
        {status}
      </div>
    </>
  );
}

function DistrictBlock({ name, children }: { name: string; children: ReactNode }) {
  const { t } = useLocale();
  const id = useId();
  return (
    <section aria-labelledby={id} className="space-y-4 rounded-md border border-slate-300 bg-slate-50 p-3">
      <h3 id={id} className="text-sm font-semibold text-slate-900">
        {t("profileDistrictValue", { district: name })}
      </h3>
      {children}
    </section>
  );
}
