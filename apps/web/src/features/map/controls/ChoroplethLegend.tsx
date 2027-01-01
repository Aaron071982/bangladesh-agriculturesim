"use client";

import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";

import type { MapMetric } from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

import type { Classification, ClassifyMethod } from "../choropleth";
import { formatPeriod, formatUnit, formatValue } from "../format";

/** The stripes drawn on the map for units without data (see engines/adminLayers.ts). */
export const NO_DATA_SWATCH =
  "repeating-linear-gradient(135deg, #64748b 0 1px, #e8f4ef 1px 6px)";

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
  metric,
  period,
  classification,
  noDataCount,
  method,
  onMethod,
}: {
  metric: MapMetric;
  period: string | null;
  classification: Classification;
  noDataCount: number;
  method: ClassifyMethod;
  onMethod: (method: ClassifyMethod) => void;
}) {
  const { t, locale } = useLocale();
  const value = (n: number) => formatValue(n, locale);
  return (
    <section
      data-testid="map-legend"
      aria-label={t("mapLegend")}
      className="w-full rounded-md border border-slate-300 bg-white p-3 text-xs text-slate-700 md:w-56"
    >
      <h2 className="text-sm font-semibold text-slate-900">{locale === "bn" ? metric.label_bn : metric.label_en}</h2>
      <p className="text-xs">
        {formatUnit(metric.unit, locale)}
        {period && ` · ${formatPeriod(period, locale, metric.group)}`}
      </p>
      <ul className="my-2 space-y-1 tabular-nums text-slate-900">
        {classification.classes.map((c) => (
          <li key={c.color} className="flex items-center gap-2">
            <Swatch background={c.color} />
            {c.min === c.max ? value(c.min) : `${value(c.min)} – ${value(c.max)}`}
          </li>
        ))}
        <li className="flex items-center gap-2">
          <Swatch background={NO_DATA_SWATCH} />
          {t("mapNoData")} ({value(noDataCount)})
        </li>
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
      <p className="mt-2 text-xs">{locale === "bn" ? metric.note_bn : metric.note_en}</p>
      <p className="mt-1 line-clamp-2 text-xs" title={metric.citation ?? undefined}>
        {t("mapSource", { source: metric.citation ?? metric.dataset_slug })}
      </p>
    </section>
  );
}
