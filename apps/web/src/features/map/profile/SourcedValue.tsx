"use client";

import Link from "next/link";

import { DataNatureBadge } from "@/components/ui/Badges";
import type { ProfileItem, ProfileSource } from "@/lib/api/schemas";
import { useLocale, type MessageKey } from "@/lib/i18n/LocaleContext";

import { formatPeriod, formatUnit, formatValue } from "../format";

const WORDS: Record<string, MessageKey> = {
  mangrove_coastal: "valueMangrove",
  built_up: "valueBuiltUp",
  water_wetland: "valueWater",
  tree_cover: "valueTreeCover",
  cropland: "valueCropland",
  mixed: "valueMixed",
  high: "valueHigh",
  moderate: "valueModerate",
  marginal: "valueMarginal",
  unsuitable: "valueUnsuitable",
  incomplete_data: "valueIncomplete",
};
const NATURES: Record<NonNullable<ProfileItem["data_nature"]>, MessageKey> = {
  observed: "natureObserved",
  estimated: "natureEstimated",
  forecast: "natureForecast",
  scenario: "natureScenario",
  reference: "natureReference",
};
/** Units that only say what kind of value it is, which the label already does. */
export const SILENT_UNITS = new Set(["category", "class", "pH"]);

/** Crop seasons look like months, so their periods need to be told apart. */
export const isCrop = (id: string) => /^(boro|aman|aus)_/.test(id);

/** A value without its unit: a number, or the name of a class. */
export function useValueText(): (value: number | string) => string {
  const { t, locale } = useLocale();
  return (value) =>
    typeof value === "number" ? formatValue(value, locale) : WORDS[value] ? t(WORDS[value]) : value;
}

function Note({ item }: { item: ProfileItem }) {
  const { locale } = useLocale();
  const note = locale === "bn" ? (item.note_bn ?? item.note) : item.note;
  return note ? <p className="text-xs text-slate-600">{note}</p> : null;
}

/** Nature, period and source of a value, with its note unless that is shown elsewhere. */
export function Provenance({
  item,
  sources,
  hasNote = true,
}: {
  item: ProfileItem;
  sources: ProfileSource[];
  hasNote?: boolean;
}) {
  const { t, locale } = useLocale();
  const { data_nature: nature, dataset_slug: slug, period } = item;
  return (
    <>
      {slug && (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-600">
          {nature && <DataNatureBadge nature={nature} label={t(NATURES[nature])} />}
          {period && <span>{formatPeriod(period, locale, isCrop(item.id) ? "crops" : undefined)}</span>}
          <Link
            href={`/datasets/${encodeURIComponent(slug)}`}
            className="underline underline-offset-2 hover:text-slate-900"
          >
            {sources.find((s) => s.dataset_slug === slug)?.title ?? slug}
          </Link>
        </p>
      )}
      {hasNote && <Note item={item} />}
    </>
  );
}

/**
 * Values with their unit, period, nature and source. Neighbours from one source and period are
 * listed together, so the source is read once and not after every line.
 */
export function SourcedValues({ items, sources }: { items: ProfileItem[]; sources: ProfileSource[] }) {
  const { t, locale } = useLocale();
  const valueText = useValueText();
  const groups: ProfileItem[][] = [];
  for (const item of items) {
    const last = groups.at(-1);
    const same =
      last &&
      (["dataset_slug", "period", "data_nature"] as const).every((key) => last[0]![key] === item[key]);
    if (same) last.push(item);
    else groups.push([item]);
  }

  return (
    <div className="space-y-4">
      {groups.map((group) => {
        const head = group[0]!;
        const sharesNote = group.every((i) => i.note === head.note);
        return (
          <div key={head.id} data-testid={`values-${head.dataset_slug}-${head.period}`} className="space-y-1.5">
            <dl className="divide-y divide-slate-100">
              {group.map((item) => (
                <div key={item.id} className="flex flex-wrap items-baseline justify-between gap-x-4 py-1.5">
                  <dt className="min-w-0 max-w-[65%] text-sm text-slate-700">
                    {locale === "bn" ? item.label_bn : item.label_en}
                    {!sharesNote && <Note item={item} />}
                  </dt>
                  {item.value === null || item.value === undefined ? (
                    <dd className="text-sm text-slate-600">
                      {t("mapNoData")}
                      <span className="block text-xs">{item.null_reason}</span>
                    </dd>
                  ) : (
                    <dd className="text-sm font-semibold tabular-nums text-slate-900">
                      {valueText(item.value)}
                      {item.unit && !SILENT_UNITS.has(item.unit) && ` ${formatUnit(item.unit, locale)}`}
                    </dd>
                  )}
                </div>
              ))}
            </dl>
            <Provenance item={head} sources={sources} hasNote={sharesNote} />
          </div>
        );
      })}
    </div>
  );
}
