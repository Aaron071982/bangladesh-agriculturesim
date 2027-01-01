"use client";

import { useMemo, useState } from "react";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";

import { ChartCanvas } from "@/components/charts/EChart";
import type { ProfileSeries } from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

import { formatPeriod, formatUnit, formatValue } from "../format";

/** The colours these crops have on the crops page. */
const COLORS: Record<string, string> = { boro: "#006a4e", aman: "#0284c7", aus: "#d97706" };
const MEASURES = [
  ["yield", "profileYield"],
  ["production", "profileProduction"],
  ["area", "profileArea"],
] as const;

export default function CropTrend({ series }: { series: ProfileSeries[] }) {
  const { t, locale } = useLocale();
  const [measure, setMeasure] = useState<string>("yield");
  const shown = useMemo(() => series.filter((s) => s.id.endsWith(`_${measure}`)), [series, measure]);
  const periods = useMemo(
    () => [...new Set(shown.flatMap((s) => s.points.map((p) => p.period)))].sort(),
    [shown],
  );
  const valueOf = (s: ProfileSeries, period: string) => s.points.find((p) => p.period === period)?.value ?? null;
  const name = (s: ProfileSeries) => (locale === "bn" ? s.label_bn : s.label_en);
  const unit = shown[0] ? formatUnit(shown[0].unit, locale) : "";

  const option = useMemo(
    () => ({
      animation: false,
      grid: { left: 4, right: 12, top: 34, bottom: 4, containLabel: true },
      legend: { top: 0, left: 0, itemHeight: 8, textStyle: { color: "#334155", fontSize: 12 } },
      tooltip: {
        trigger: "axis",
        confine: true,
        valueFormatter: (v: number | null | undefined) =>
          v == null ? t("mapNoData") : `${formatValue(v, locale)} ${unit}`,
      },
      xAxis: {
        type: "category",
        data: periods.map((p) => formatPeriod(p, locale, "crops")),
        axisLabel: { color: "#475569", fontSize: 11, hideOverlap: true },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
      },
      yAxis: {
        type: "value",
        axisLabel: {
          color: "#475569",
          fontSize: 11,
          formatter: (v: number) =>
            new Intl.NumberFormat(locale === "bn" ? "bn-BD" : "en-GB", { notation: "compact" }).format(v),
        },
        splitLine: { lineStyle: { color: "#e2e8f0" } },
      },
      series: shown.map((s) => ({
        name: locale === "bn" ? s.label_bn : s.label_en,
        type: "line",
        connectNulls: false,
        symbol: "circle",
        symbolSize: 8,
        lineStyle: { width: 2 },
        itemStyle: { color: COLORS[s.id.split("_")[0]!] ?? "#334155", borderColor: "#ffffff", borderWidth: 1 },
        data: periods.map((p) => s.points.find((point) => point.period === p)?.value ?? null),
      })),
    }),
    [shown, periods, locale, t, unit],
  );

  if (!series.length) return null;
  const title = t("profileCropTrend", { period: formatPeriod(periods[0] ?? "", locale, "crops") });
  return (
    <section className="space-y-2" aria-label={title}>
      <h3 className="text-sm font-semibold text-slate-900">
        {title} <span className="font-normal text-slate-600">({unit})</span>
      </h3>
      <SegmentedControl size="sm" label={t("profileMeasure")} value={measure} onChange={setMeasure}>
        {MEASURES.map(([id, key]) => (
          <SegmentedControlItem key={id} value={id} label={t(key)} />
        ))}
      </SegmentedControl>
      <ChartCanvas option={option} label={`${title} (${unit})`} className="h-56" />
      <details className="text-sm">
        <summary className="cursor-pointer text-slate-700">{t("profileAsTable")}</summary>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-xs">
            <caption className="sr-only">{`${title} (${unit})`}</caption>
            <thead>
              <tr className="border-b border-slate-200 text-slate-600">
                <th scope="col" className="py-1 pr-2 text-left font-medium">
                  {t("profileSeason")}
                </th>
                {shown.map((s) => (
                  <th key={s.id} scope="col" className="py-1 pl-2 text-right font-medium">
                    {name(s)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {periods.map((p) => (
                <tr key={p} className="border-b border-slate-100">
                  <th scope="row" className="py-1 pr-2 text-left font-normal text-slate-700">
                    {formatPeriod(p, locale, "crops")}
                  </th>
                  {shown.map((s) => {
                    const value = valueOf(s, p);
                    return (
                      <td key={s.id} className="py-1 pl-2 text-right tabular-nums text-slate-900">
                        {value === null ? t("mapNoData") : formatValue(value, locale)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
