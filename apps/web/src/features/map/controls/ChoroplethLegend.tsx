"use client";

import type { ReactNode } from "react";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";

import { useLocale } from "@/lib/i18n/LocaleContext";

import type { Classification, ClassifyMethod } from "../choropleth";
import { formatValue } from "../format";

/** The stripes drawn on the map for units without data (see engines/adminLayers.ts). */
export const NO_DATA_SWATCH =
  "repeating-linear-gradient(135deg, #64748b 0 1px, #e8f4ef 1px 6px)";

/** A change that cannot be told from zero: its colour shows through white stripes. */
export const UNCERTAIN_SWATCH = "repeating-linear-gradient(45deg, #ffffff 0 3px, #8a8f98 3px 7px)";

export function Swatch({ background }: { background: string }) {
  return (
    <span
      aria-hidden
      className="inline-block h-3.5 w-5 shrink-0 rounded-sm border border-slate-400"
      style={{ background }}
    />
  );
}

export function ChoroplethLegend({
  title,
  subtitle,
  classification,
  gaps,
  method,
  onMethod,
  children,
}: {
  title: string;
  /** Unit and period. */
  subtitle: string;
  classification: Classification;
  /** Hatched units: why, and how many. */
  gaps: { label: string; count: number; background?: string }[];
  method: ClassifyMethod;
  onMethod: (method: ClassifyMethod) => void;
  /** Notes and source. */
  children?: ReactNode;
}) {
  const { t, locale } = useLocale();
  const value = (n: number) => formatValue(n, locale);
  return (
    <section
      data-testid="map-legend"
      aria-label={t("mapLegend")}
      className="w-full rounded-md border border-slate-300 bg-white p-3 text-xs text-slate-700 md:w-56"
    >
      <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
      <p className="text-xs">{subtitle}</p>
      <ul className="my-2 space-y-1 tabular-nums text-slate-900">
        {classification.classes.map((c) => (
          <li key={c.color} className="flex items-center gap-2">
            <Swatch background={c.color} />
            {c.min === c.max ? value(c.min) : `${value(c.min)} – ${value(c.max)}`}
          </li>
        ))}
        {gaps.map((gap) => (
          <li key={gap.label} className="flex items-center gap-2">
            <Swatch background={gap.background ?? NO_DATA_SWATCH} />
            {gap.label} ({value(gap.count)})
          </li>
        ))}
      </ul>
      <SegmentedControl
        size="sm"
        label={t("mapClasses")}
        value={method}
        onChange={(v) => onMethod(v as ClassifyMethod)}
      >
        <SegmentedControlItem value="quantile" label={t("mapClassesQuantile")} />
        <SegmentedControlItem value="equal" label={t("mapClassesEqual")} />
      </SegmentedControl>
      {children}
    </section>
  );
}
