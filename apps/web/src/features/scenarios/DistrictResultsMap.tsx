"use client";

import { useMemo, useState } from "react";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Selector } from "@astryxdesign/core/Selector";

import { AstryxTheme } from "@/components/ui/AstryxTheme";
import { DataNatureBadge, DemoBadge } from "@/components/ui/Badges";
import type { ClassifyMethod } from "@/features/map/choropleth";
import { ChoroplethLegend, UNCERTAIN_SWATCH } from "@/features/map/controls/ChoroplethLegend";
import { MapTooltip } from "@/features/map/controls/MapTooltip";
import { formatChange, formatUnit, formatValue } from "@/features/map/format";
import { useRevalidated } from "@/features/map/hooks/useRevalidated";
import { useThematic } from "@/features/map/hooks/useThematic";
import { MapViewport } from "@/features/map/MapViewport";
import { BANGLADESH_BOUNDS, BANGLADESH_VIEW, type MapLayerDescriptor, type MapSelection } from "@/features/map/types";
import {
  districtResultsSchema,
  envelope,
  spatialLayerMetadataSchema,
  type DistrictResults,
} from "@/lib/api/schemas";
import { useLocale, type MessageKey } from "@/lib/i18n/LocaleContext";

import { CoefficientNote, useDeltaText } from "./RunNotes";

const resultsEnvelope = envelope(districtResultsSchema);
const metadataEnvelope = envelope(spatialLayerMetadataSchema);

const DEFAULT_METRIC = "production_mt";
type District = DistrictResults["districts"][number];
type Output = District["outputs"][number];
type Mode = "absolute" | "percent";

/** The API names results in English. */
const NAMES: Record<string, MessageKey> = {
  yield_t_ha: "simYield",
  area_ha: "simArea",
  production_mt: "simProduction",
  gross_irrigation_mm: "simIrrigationDepth",
  irrigation_volume_mcm: "simIrrigationVolume",
  gross_margin_bdt_ha: "simMargin",
  fiscal_subsidy_outlay_m_bdt: "simSubsidy",
};

/** The change in every district under an all-district run, as a map, as a table, and one by one. */
export function DistrictResultsMap({ runId }: { runId: number }) {
  const { t, locale, formatPlaceName } = useLocale();
  const deltaText = useDeltaText();
  const results = useRevalidated(`/scenarios/runs/${runId}/districts`, resultsEnvelope);
  const boundaries = useRevalidated("/spatial/layers/admin-boundaries/metadata", metadataEnvelope);
  const [metricCode, setMetricCode] = useState(DEFAULT_METRIC);
  const [mode, setMode] = useState<Mode>("absolute");
  const [method, setMethod] = useState<ClassifyMethod>("quantile");
  const [selectedCode, setSelectedCode] = useState<string | null>(null);
  const [hover, setHover] = useState<{ unit: MapSelection; point: { x: number; y: number } } | null>(null);

  const districts = useMemo(() => results.data?.districts ?? [], [results.data]);
  const byCode = useMemo(
    () =>
      new Map(
        districts.map((d) => [
          d.admin_code,
          { district: d, output: d.outputs.find((o) => o.metric_code === metricCode) },
        ]),
      ),
    [districts, metricCode],
  );
  const values = useMemo(() => {
    if (!districts.length) return null;
    return Object.fromEntries(
      [...byCode].map(([code, { output }]) => [
        code,
        (mode === "percent" ? output?.delta_pct : output?.delta_value) ?? null,
      ]),
    );
  }, [districts, byCode, mode]);
  const key = [runId, metricCode, mode, method].join("|");
  const { classification, thematic } = useThematic(values, key, method, true);

  const uncertain = [...byCode].filter(([, { output }]) => output?.spans_zero).map(([code]) => code);
  const undefinedCount = [...byCode.values()].filter(
    ({ output }) => mode === "percent" && output?.delta_pct_null_reason === "baseline_zero",
  ).length;
  const shown = [...byCode.values()].flatMap(({ output }) => output ?? []);
  const hasInterval = shown.some((o) => o.lower_95 !== null);

  const version = results.data?.boundary_version;
  const isDemo = results.data?.is_demo ?? false;
  const layers = useMemo(
    (): MapLayerDescriptor[] =>
      version
        ? [
            {
              id: "admin-boundaries",
              title: "Administrative boundaries",
              kind: "admin-boundaries",
              sourcePath: `/spatial/tiles/admin-boundaries/${encodeURIComponent(version)}/{z}/{x}/{y}`,
              datasetSlug: "admin-boundaries",
              dataNature: "reference",
              isDemo,
              visible: true,
              opacity: 1,
            },
          ]
        : [],
    [version, isDemo],
  );

  if (results.status === "error") {
    return (
      <p role="alert" className="text-sm text-red-800">
        {t("simResultsFailed", { message: results.error ?? "" })}
      </p>
    );
  }
  if (!results.data) {
    return (
      <p role="status" className="text-sm text-slate-600">
        {t("simResultsLoading")}
      </p>
    );
  }

  const number = (n: number | null) => (n === null ? "—" : formatValue(n, locale));
  const change = (n: number | null) => (n === null ? "—" : formatChange(n, locale));
  const interval = (low: number | null, high: number | null) =>
    low === null || high === null ? t("simNoInterval") : `${number(low)}\u00a0– ${number(high)}`;
  const nameOf = (d: District) => formatPlaceName(d.admin_name_en, d.admin_name_bn).label;
  const labelOf = (o: Output) => {
    const message = NAMES[o.metric_code];
    return locale === "bn" && message ? t(message) : o.metric_label;
  };
  // Every district has the same results, so any finished one can name them. National rows of the
  // food balance are not about districts.
  const offered = (districts.find((d) => d.outputs.length)?.outputs ?? []).filter(
    (o) => !o.metric_code.startsWith("national_"),
  );
  const metric = offered.find((o) => o.metric_code === metricCode);
  const unit = metric ? formatUnit(metric.unit, locale) : "";
  const changeText = (o: Output | undefined) => {
    if (!o) return t("mapNoData");
    if (mode === "percent") return deltaText(o);
    return o.delta_value === null ? t("mapNoData") : `${change(o.delta_value)} ${unit}`;
  };

  const noData = (thematic?.noDataCodes.length ?? 0) - undefinedCount;
  const hovered = hover && byCode.get(hover.unit.code);
  const selected = selectedCode ? byCode.get(selectedCode)?.district : undefined;

  return (
    <AstryxTheme>
      <section
        aria-labelledby="district-results-title"
        className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id="district-results-title" className="text-base font-semibold text-slate-900">
            {t("simResultsTitle")}
          </h3>
          <span className="flex flex-wrap gap-1.5">
            {isDemo && <DemoBadge />}
            <DataNatureBadge nature="scenario" label={t("natureScenario")} />
          </span>
        </div>
        {results.error && (
          <p role="alert" className="text-sm text-red-800">
            {t("mapRefreshFailed", { message: results.error })}
          </p>
        )}
        <CoefficientNote />
        <div className="flex flex-wrap items-end gap-3">
          <Selector
            label={t("simResult")}
            value={metricCode}
            width={300}
            options={offered.map((o) => ({ value: o.metric_code, label: labelOf(o) }))}
            onChange={(code) => code && setMetricCode(code)}
          />
          <SegmentedControl label={t("simShowChange")} value={mode} onChange={(v) => setMode(v as Mode)}>
            <SegmentedControlItem value="absolute" label={t("simChangeAbsolute")} />
            <SegmentedControlItem value="percent" label={t("simChangePercent")} />
          </SegmentedControl>
        </div>
        {metric && !hasInterval && <p className="text-sm text-slate-700">{t("simMetricNoInterval")}</p>}

        {version && (
          <div>
            <div className="relative h-[60vh] min-h-96">
              <MapViewport
                viewState={BANGLADESH_VIEW}
                fitBounds={BANGLADESH_BOUNDS}
                layers={layers}
                level="district"
                boundaryVersion={version}
                selectedLevel="district"
                selectedCode={selectedCode}
                hoveredCode={hover?.unit.code ?? null}
                thematic={thematic && { ...thematic, uncertainCodes: uncertain }}
                onFeatureSelect={(next) => byCode.has(next.code) && setSelectedCode(next.code)}
                onFeatureHover={(next, point) => setHover(next && point ? { unit: next, point } : null)}
              />
              {hover && hovered && (
                <MapTooltip
                  point={hover.point}
                  name={nameOf(hovered.district)}
                  code={hover.unit.code}
                  value={changeText(hovered.output)}
                  detail={hovered.output?.spans_zero ? t("simUncertain") : metric && labelOf(metric)}
                />
              )}
            </div>
            {classification && metric && (
              <div className="mt-3">
                <ChoroplethLegend
                  title={labelOf(metric)}
                  subtitle={t("simChangeUnit", { unit: mode === "percent" ? "%" : unit })}
                  classification={classification}
                  gaps={[
                    ...(uncertain.length
                      ? [{ label: t("simUncertain"), count: uncertain.length, background: UNCERTAIN_SWATCH }]
                      : []),
                    ...(undefinedCount ? [{ label: t("simUndefinedChange"), count: undefinedCount }] : []),
                    { label: t("mapNoData"), count: noData },
                  ]}
                  method={method}
                  onMethod={setMethod}
                />
              </div>
            )}
            {boundaries.data?.attribution && (
              <p className="mt-2 text-xs text-slate-600">{boundaries.data.attribution}</p>
            )}
          </div>
        )}

        {selected ? (
          <DistrictTable
            name={nameOf(selected)}
            nullReason={selected.null_reason}
            rows={selected.outputs.filter((o) => !o.metric_code.startsWith("national_"))}
            cells={(o) => [
              number(o.baseline_value),
              number(o.scenario_value),
              change(o.delta_value),
              deltaText(o),
              interval(o.lower_80, o.upper_80),
              interval(o.lower_95, o.upper_95),
            ]}
            labelOf={labelOf}
          />
        ) : (
          <p className="text-sm text-slate-600">{t("simChooseDistrict")}</p>
        )}

        <details className="text-sm">
          <summary className="cursor-pointer text-slate-700">{t("profileAsTable")}</summary>
          <div className="mt-2 max-h-96 overflow-auto" tabIndex={0} role="group" aria-label={t("simResultsTitle")}>
            <table className="w-full text-sm">
              <caption className="sr-only">{metric && `${labelOf(metric)} (${unit})`}</caption>
              <thead className="text-slate-600">
                <tr>
                  {[
                    t("mapLevelDistrict"),
                    t("simBaseline"),
                    t("simScenario"),
                    t("simChangeAbsolute"),
                    t("simChangePercent"),
                    t("simRemark"),
                  ].map((head, i) => (
                    <th
                      key={head}
                      scope="col"
                      className={`sticky top-0 border-b border-slate-300 bg-white px-2 py-1.5 font-medium ${i && i < 5 ? "text-right" : "text-left"}`}
                    >
                      {head}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[...byCode.values()].map(({ district, output }) => (
                  <tr key={district.admin_code} className="border-b border-slate-100">
                    <th scope="row" className="px-2 py-1 text-left font-normal">
                      <button
                        type="button"
                        className="text-brand-800 underline"
                        onClick={() => setSelectedCode(district.admin_code)}
                      >
                        {nameOf(district)}
                      </button>
                    </th>
                    {[
                      number(output?.baseline_value ?? null),
                      number(output?.scenario_value ?? null),
                      change(output?.delta_value ?? null),
                      output ? deltaText(output) : "—",
                    ].map((text, i) => (
                      <td key={i} className="px-2 py-1 text-right tabular-nums text-slate-900">
                        {text}
                      </td>
                    ))}
                    <td className="px-2 py-1 text-xs text-slate-600">
                      {district.null_reason ?? (output?.spans_zero ? t("simUncertain") : "")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>
    </AstryxTheme>
  );
}

function DistrictTable({
  name,
  nullReason,
  rows,
  cells,
  labelOf,
}: {
  name: string;
  nullReason: string | null;
  rows: Output[];
  cells: (output: Output) => string[];
  labelOf: (output: Output) => string;
}) {
  const { t, locale } = useLocale();
  return (
    <div className="overflow-x-auto" tabIndex={0} role="group" aria-label={name} aria-live="polite">
      <table className="w-full text-sm">
        <caption className="pb-1 text-left text-sm font-semibold text-slate-900">{name}</caption>
        <thead className="text-slate-600">
          <tr>
            {[
              t("simResult"),
              t("simBaseline"),
              t("simScenario"),
              t("simChangeAbsolute"),
              t("simChangePercent"),
              t("simInterval80"),
              t("simInterval95"),
            ].map((head, i) => (
              <th
                key={head}
                scope="col"
                className={`border-b border-slate-300 px-2 py-1.5 font-medium ${i ? "text-right" : "text-left"}`}
              >
                {head}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((o) => (
            <tr key={o.metric_code} className="border-b border-slate-100">
              <th scope="row" className="px-2 py-1.5 text-left font-normal text-slate-700">
                {labelOf(o)} <span className="text-xs text-slate-600">({formatUnit(o.unit, locale)})</span>
              </th>
              {cells(o).map((text, i) => (
                <td key={i} className="px-2 py-1.5 text-right tabular-nums text-slate-900">
                  {text}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {nullReason && <p className="py-2 text-sm text-slate-700">{nullReason}</p>}
    </div>
  );
}
