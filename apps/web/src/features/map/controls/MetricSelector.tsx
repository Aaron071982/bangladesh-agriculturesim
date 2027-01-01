"use client";

import { Selector } from "@astryxdesign/core/Selector";

import type { MapMetric } from "@/lib/api/schemas";
import { useLocale, type MessageKey } from "@/lib/i18n/LocaleContext";

import { formatPeriod } from "../format";
import { NO_METRIC } from "../map-state";

const GROUPS: [string, MessageKey][] = [
  ["crops", "mapGroupCrops"],
  ["climate", "mapGroupClimate"],
  ["flood", "mapGroupFlood"],
  ["prices", "mapGroupPrices"],
  ["landscape", "mapGroupLandscape"],
];

export function MetricSelector({
  metrics,
  metric,
  period,
  isDisabled,
  onMetric,
  onPeriod,
}: {
  metrics: MapMetric[];
  /** The metric in use; null for no colouring. */
  metric: MapMetric | null;
  /** The period in use. */
  period: string | null;
  isDisabled: boolean;
  onMetric: (id: string) => void;
  onPeriod: (period: string) => void;
}) {
  const { t, locale } = useLocale();
  const label = (m: MapMetric) => (locale === "bn" ? m.label_bn : m.label_en);
  return (
    <>
      <Selector
        label={t("mapColourBy")}
        value={metric?.id ?? NO_METRIC}
        isDisabled={isDisabled}
        width={250}
        options={[
          { value: NO_METRIC, label: t("mapNoColour") },
          ...GROUPS.flatMap(([group, title]) => {
            const options = metrics.filter((m) => m.group === group).map((m) => ({ value: m.id, label: label(m) }));
            return options.length ? [{ type: "section" as const, title: t(title), options }] : [];
          }),
        ]}
        onChange={(id) => id && onMetric(id)}
      />
      {metric && (
        <Selector
          label={t("mapPeriod")}
          value={period ?? undefined}
          isDisabled={isDisabled || metric.available_periods.length < 2}
          hasSearch={metric.available_periods.length > 15}
          width={190}
          options={metric.available_periods.map((p) => ({ value: p, label: formatPeriod(p, locale, metric.group) }))}
          onChange={(p) => p && onPeriod(p)}
        />
      )}
    </>
  );
}
