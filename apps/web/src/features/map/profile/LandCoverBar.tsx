"use client";

import { useMemo } from "react";

import { ChartCanvas } from "@/components/charts/EChart";
import type { ProfileItem } from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

import { Swatch } from "../controls/ChoroplethLegend";
import { formatValue } from "../format";

/** WorldCover's own class colours, as in the land cover layer of the map. */
const COLORS: Record<string, string> = {
  lc_10: "#006400",
  lc_20: "#ffbb22",
  lc_30: "#ffff4c",
  lc_40: "#f096ff",
  lc_50: "#fa0000",
  lc_60: "#b4b4b4",
  lc_70: "#f0f0f0",
  lc_80: "#0064c8",
  lc_90: "#0096a0",
  lc_95: "#00cf75",
  lc_100: "#fae6a0",
};
const OTHER = "#ffffff";

export default function LandCoverBar({ items }: { items: ProfileItem[] }) {
  const { t, locale } = useLocale();
  const title = t("profileLandCover");
  const rows = useMemo(
    () =>
      items
        .flatMap((i) =>
          typeof i.value === "number" && i.value > 0
            ? [{ id: i.id, label: locale === "bn" ? i.label_bn : i.label_en, value: i.value }]
            : [],
        )
        .sort((a, b) => b.value - a.value),
    [items, locale],
  );
  const option = useMemo(
    () => ({
      animation: false,
      grid: { left: 0, right: 0, top: 0, bottom: 0 },
      xAxis: { type: "value", max: 100, show: false },
      yAxis: { type: "category", data: [title], show: false },
      tooltip: {
        trigger: "item",
        confine: true,
        formatter: (p: { seriesName: string; value: number }) => `${p.seriesName}: ${formatValue(p.value, locale)} %`,
      },
      series: rows.map((r) => ({
        name: r.label,
        type: "bar",
        stack: "cover",
        barWidth: "100%",
        data: [r.value],
        itemStyle: { color: COLORS[r.id] ?? OTHER, borderColor: "#ffffff", borderWidth: r.value > 1 ? 1 : 0 },
      })),
    }),
    [rows, title, locale],
  );

  return (
    <div className="space-y-2">
      <ChartCanvas option={option} label={title} className="h-6" />
      <table className="w-full text-sm">
        <caption className="sr-only">{title}</caption>
        <thead className="sr-only">
          <tr>
            <th scope="col">{title}</th>
            <th scope="col">{t("profileShare")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <th scope="row" className="py-1 text-left font-normal text-slate-700">
                <span className="flex items-center gap-2">
                  <Swatch background={COLORS[r.id] ?? OTHER} />
                  {r.label}
                </span>
              </th>
              <td className="py-1 text-right font-semibold tabular-nums text-slate-900">
                {formatValue(r.value, locale)} %
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
