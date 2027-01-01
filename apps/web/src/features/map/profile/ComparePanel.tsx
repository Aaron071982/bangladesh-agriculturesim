"use client";

import Link from "next/link";
import { Button } from "@astryxdesign/core/Button";

import { AstryxTheme } from "@/components/ui/AstryxTheme";
import { DemoBadge } from "@/components/ui/Badges";
import type { ProfileItem, UnitProfile } from "@/lib/api/schemas";
import { useLocale, type MessageKey } from "@/lib/i18n/LocaleContext";

import { formatPeriod, formatUnit } from "../format";
import { useUnitProfile } from "../hooks/useUnitProfile";
import { isCrop, SILENT_UNITS, useValueText } from "./SourcedValue";

const SECTIONS = [
  ["landscape", "profileLandscape"],
  ["crops", "profileCrops"],
  ["climate", "profileClimate"],
  ["drought_heat", "profileDroughtHeat"],
  ["flood", "profileFlood"],
  ["soil", "profileSoil"],
  ["prices", "profileMarkets"],
] as const satisfies readonly (readonly [keyof UnitProfile, MessageKey])[];

const held = (item: ProfileItem | undefined) => item?.value !== null && item?.value !== undefined;

/** Up to three areas side by side: one metric, unit and period per row. */
/** Highest values ever seen. Each area has its own date, and the values can still be compared. */
const RECORDS = new Set(["flood_peak"]);

export function ComparePanel({
  codes,
  boundaryVersion,
  onRemove,
}: {
  codes: string[];
  boundaryVersion: string | null;
  onRemove: (code: string) => void;
}) {
  const { t, locale, formatPlaceName } = useLocale();
  const valueText = useValueText();
  // One hook per possible column; see MAX_PINS.
  const first = useUnitProfile(codes[0] ?? null, boundaryVersion);
  const second = useUnitProfile(codes[1] ?? null, boundaryVersion);
  const third = useUnitProfile(codes[2] ?? null, boundaryVersion);
  const columns = [first, second, third].slice(0, codes.length).map((res, i) => ({ code: codes[i]!, ...res }));
  const sources = columns.flatMap((c) => c.data?.sources ?? []);

  return (
    <AstryxTheme>
      <section
        aria-labelledby="compare-title"
        className="mt-4 rounded-lg border border-slate-200 bg-white p-4 text-sm"
      >
        <h2 id="compare-title" className="text-base font-semibold text-slate-900">
          {t("compareTitle")}
        </h2>
        {codes.length === 1 && <p className="mt-1 text-slate-700">{t("compareAddAnother")}</p>}
        <div className="mt-2 max-h-[70dvh] overflow-auto" tabIndex={0} role="group" aria-labelledby="compare-title">
          <table className="w-full border-separate border-spacing-0">
            <thead>
              <tr>
                <td className="sticky left-0 top-0 z-20 border-b border-slate-300 bg-white" />
                {columns.map((c) => {
                  const unit = c.data?.identity;
                  const name = unit ? formatPlaceName(unit.name_en, unit.name_bn).label : c.code;
                  return (
                    <th
                      key={c.code}
                      scope="col"
                      className="sticky top-0 z-10 min-w-32 border-b border-slate-300 bg-white px-3 py-2 text-right align-bottom"
                    >
                      <span className="block font-semibold text-slate-900">{name}</span>
                      {unit?.is_demo && <DemoBadge />}
                      {c.error && (
                        <span className="block text-xs font-normal text-red-800">
                          {t(c.data ? "mapRefreshFailed" : "profileFailed", { message: c.error })}
                        </span>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        label={t("compareRemove", { name })}
                        onClick={() => onRemove(c.code)}
                      >
                        {t("compareRemoveShort")}
                      </Button>
                    </th>
                  );
                })}
                <th
                  scope="col"
                  className="sticky top-0 z-10 min-w-40 border-b border-slate-300 bg-white px-3 py-2 text-left align-bottom font-medium text-slate-600"
                >
                  {t("compareSource")}
                </th>
              </tr>
            </thead>
            {SECTIONS.map(([key, title]) => {
              const itemsOf = columns.map((c) => c.data?.[key].items ?? []);
              const ids = [...new Set(itemsOf.flat().map((i) => i.id))];
              if (!ids.length) return null;
              return (
                <tbody key={key}>
                  <tr>
                    <th
                      scope="rowgroup"
                      colSpan={columns.length + 2}
                      className="bg-slate-50 px-2 py-1.5 text-left font-semibold text-slate-900"
                    >
                      {t(title)}
                    </th>
                  </tr>
                  {ids.map((id) => {
                    const cells = itemsOf.map((items) => items.find((i) => i.id === id));
                    // The row is about the newest period that any area has a figure for.
                    const lead =
                      cells
                        .filter(held)
                        .sort((a, b) => (b!.period ?? "").localeCompare(a!.period ?? ""))[0] ?? cells.find(Boolean)!;
                    const group = isCrop(id) ? "crops" : undefined;
                    const source = sources.find((s) => s.dataset_slug === lead.dataset_slug);
                    return (
                      <tr key={id}>
                        <th
                          scope="row"
                          className="sticky left-0 z-10 min-w-36 border-b border-slate-100 bg-white px-2 py-1.5 text-left font-normal text-slate-700"
                        >
                          {locale === "bn" ? lead.label_bn : lead.label_en}
                          <span className="block text-xs text-slate-600">
                            {[
                              lead.unit && !SILENT_UNITS.has(lead.unit) && formatUnit(lead.unit, locale),
                              lead.period && !RECORDS.has(id) && formatPeriod(lead.period, locale, group),
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </span>
                        </th>
                        {cells.map((cell, i) => (
                          <td
                            key={columns[i]!.code}
                            className="border-b border-slate-100 px-3 py-1.5 text-right tabular-nums text-slate-900"
                          >
                            {columns[i]!.status === "loading" ? (
                              "…"
                            ) : !held(cell) ? (
                              <span className="text-xs text-slate-600">{t("mapNoData")}</span>
                            ) : RECORDS.has(id) ? (
                              <>
                                {valueText(cell!.value!)}
                                <span className="block text-xs text-slate-600">
                                  {formatPeriod(cell!.period ?? "", locale, group)}
                                </span>
                              </>
                            ) : cell!.period !== lead.period || cell!.unit !== lead.unit ? (
                              <span className="text-xs text-slate-600">
                                {t("compareOtherPeriod", { period: formatPeriod(cell!.period ?? "", locale, group) })}
                              </span>
                            ) : (
                              valueText(cell!.value!)
                            )}
                          </td>
                        ))}
                        <td className="border-b border-slate-100 px-3 py-1.5 text-left text-xs text-slate-600">
                          {lead.dataset_slug && (
                            <Link href={`/datasets/${encodeURIComponent(lead.dataset_slug)}`} className="underline">
                              {source?.title ?? lead.dataset_slug}
                            </Link>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              );
            })}
          </table>
        </div>
      </section>
    </AstryxTheme>
  );
}
