"use client";

import { useEffect, useMemo, useState } from "react";
import type * as echarts from "echarts";

import { ProvenanceChart } from "@/components/charts/EChart";
import { DataNatureBadge } from "@/components/ui/Badges";
import { Card } from "@/components/ui/Panel";
import { browserGet } from "@/lib/api/browser";
import {
  hazardExposureSchema,
  pageEnvelope,
  soilProfileSchema,
  waterBalanceSchema,
  type AdminUnit,
  type HazardExposure,
  type SoilProfile,
  type SuitabilityClass,
  type WaterBalance,
  type WaterSummary,
} from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

const EMPTY_WB: WaterBalance[] = [];
const EMPTY_HAZARDS: HazardExposure[] = [];

const SUITABILITY_STYLE: Record<SuitabilityClass, string> = {
  high: "bg-emerald-50 text-emerald-900 ring-emerald-300",
  moderate: "bg-sky-50 text-sky-900 ring-sky-300",
  marginal: "bg-amber-50 text-amber-900 ring-amber-300",
  unsuitable: "bg-red-50 text-red-900 ring-red-300",
  incomplete_data: "bg-slate-100 text-slate-700 ring-slate-300",
};

interface Props {
  summary: WaterSummary;
  districts: AdminUnit[];
}

export function WaterSoilWorkspace({ summary, districts }: Props) {
  const { formatPlaceName } = useLocale();
  const [selectedDistrict, setSelectedDistrict] = useState<string>("BD5064"); // Naogaon (Barind pilot)
  const [selectedCrop, setSelectedCrop] = useState<string>("rice_boro");

  const queryKey = `${selectedDistrict}|${selectedCrop}`;
  const [loaded, setLoaded] = useState<{
    key: string;
    seasonal: WaterBalance[];
    drought: WaterBalance[];
    hazards: HazardExposure[];
    soil: SoilProfile | null;
  }>({ key: "", seasonal: [], drought: [], hazards: [], soil: null });

  useEffect(() => {
    let cancelled = false;
    const code = encodeURIComponent(selectedDistrict);
    const crop = encodeURIComponent(selectedCrop);
    void Promise.all([
      browserGet(
        `/water/balance?admin_code=${code}&crop_code=${crop}&limit=100`,
        pageEnvelope(waterBalanceSchema),
      ),
      browserGet(
        `/water/drought?admin_code=${code}&start_year=2018&limit=200`,
        pageEnvelope(waterBalanceSchema),
      ),
      browserGet(
        `/environment/hazards?admin_code=${code}&limit=100`,
        pageEnvelope(hazardExposureSchema),
      ),
      browserGet(`/environment/soil?admin_code=${code}&limit=10`, pageEnvelope(soilProfileSchema)),
    ]).then(([wbRes, drRes, hzRes, slRes]) => {
      if (cancelled) return;
      setLoaded({
        key: queryKey,
        seasonal: wbRes.ok ? wbRes.data.data : [],
        drought: drRes.ok ? drRes.data.data : [],
        hazards: hzRes.ok ? hzRes.data.data : [],
        soil: slRes.ok ? (slRes.data.data[0] ?? null) : null,
      });
    });
    return () => {
      cancelled = true;
    };
  }, [selectedDistrict, selectedCrop, queryKey]);

  const isLoading = loaded.key !== queryKey;
  const seasonal = isLoading ? EMPTY_WB : loaded.seasonal;
  const drought = isLoading ? EMPTY_WB : loaded.drought;
  const hazards = isLoading ? EMPTY_HAZARDS : loaded.hazards;
  const soil = isLoading ? null : loaded.soil;

  const districtObj = districts.find((d) => d.code === selectedDistrict);
  const districtLabel = districtObj
    ? formatPlaceName(districtObj.name_en, districtObj.name_bn).label
    : selectedDistrict;

  const latestSeasonal = seasonal.filter((s) => s.irrigation_volume_mcm != null).at(-1) ?? seasonal.at(-1);
  const heatMonthsRecent = drought.filter((d) => (d.heat_stress_months ?? 0) > 0).length;
  const peakTmax = drought.reduce<number | null>(
    (acc, d) => (d.max_temp_c == null ? acc : acc == null ? d.max_temp_c : Math.max(acc, d.max_temp_c)),
    null,
  );

  const waterOption = useMemo<echarts.EChartsCoreOption>(() => {
    const periods = seasonal.map((s) => s.period_label);
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 56, right: 20, top: 36, bottom: 44 },
      xAxis: { type: "category", data: periods, axisLabel: { rotate: 25 } },
      yAxis: { type: "value", name: "mm / season" },
      series: [
        {
          name: "Crop water req. (ETc)",
          type: "bar",
          data: seasonal.map((s) => s.etc_mm),
          itemStyle: { color: "#0284c7" },
        },
        {
          name: "Effective rainfall (P_eff)",
          type: "bar",
          data: seasonal.map((s) => s.effective_precip_mm),
          itemStyle: { color: "#10b981" },
        },
        {
          name: "Gross irrigation (η=0.60)",
          type: "line",
          data: seasonal.map((s) => s.gross_irrigation_mm),
          lineStyle: { width: 2.4, color: "#d97706" },
          itemStyle: { color: "#d97706" },
        },
      ],
    };
  }, [seasonal]);

  const droughtOption = useMemo<echarts.EChartsCoreOption>(() => {
    const periods = drought.map((d) => d.period_label);
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 48, right: 18, top: 36, bottom: 44 },
      xAxis: { type: "category", data: periods, axisLabel: { rotate: 30 } },
      yAxis: { type: "value", name: "Z-score", min: -3, max: 3 },
      series: [
        {
          name: "SPI-3 (precip)",
          type: "line",
          showSymbol: false,
          data: drought.map((d) => d.spi_3),
          lineStyle: { width: 2, color: "#2563eb" },
          itemStyle: { color: "#2563eb" },
        },
        {
          name: "SPEI-3 (precip - ET0)",
          type: "line",
          showSymbol: false,
          data: drought.map((d) => d.spei_3),
          lineStyle: { width: 2, color: "#dc2626" },
          itemStyle: { color: "#dc2626" },
          markLine: {
            silent: true,
            symbol: "none",
            data: [
              { yAxis: -1.0, lineStyle: { color: "#b91c1c", type: "dashed" }, label: { formatter: "Moderate drought (-1.0)" } },
              { yAxis: 0, lineStyle: { color: "#94a3b8", type: "dotted" } },
            ],
          },
        },
      ],
    };
  }, [drought]);

  const floodOption = useMemo<echarts.EChartsCoreOption>(() => {
    const periods = hazards.map((h) => h.period_label);
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 64, right: 20, top: 36, bottom: 48 },
      xAxis: { type: "category", data: periods, axisLabel: { rotate: 35 } },
      yAxis: { type: "value", name: "Exposed area (ha)" },
      series: [
        {
          name: "Total flooded area (ha)",
          type: "bar",
          data: hazards.map((h) => h.exposed_area_ha),
          itemStyle: { color: "rgba(37, 99, 235, 0.35)" },
        },
        {
          name: "Flooded cropland (ha)",
          type: "bar",
          data: hazards.map((h) => h.exposed_cropland_ha),
          itemStyle: { color: "#0f766e" },
        },
      ],
    };
  }, [hazards]);

  return (
    <div className="space-y-6" data-testid="water-soil-workspace">
      {/* National KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card title="National Boro irrigation" badge={<DataNatureBadge nature="estimated" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {summary.national_boro_gross_irrigation_mcm != null
              ? (summary.national_boro_gross_irrigation_mcm / 1000).toFixed(2)
              : "—"}{" "}
            <span className="text-xs font-normal text-slate-600">km³ / season</span>
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Crop-year <strong>{summary.latest_crop_year ?? "—"}</strong> · Mean{" "}
            <strong>{summary.mean_boro_gross_irrigation_mm?.toFixed(0) ?? "—"} mm</strong> (η=
            {summary.irrigation_efficiency})
          </p>
          <p className="mt-1 text-[11px] text-slate-600">WATER-03 · FAO-56 + BRRI/BBS area</p>
        </Card>

        <Card title="30-yr drought baseline" badge={<DataNatureBadge nature="estimated" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {summary.districts_with_water_balance} / 64{" "}
            <span className="text-xs font-normal text-slate-600">districts</span>
          </p>
          <p className="mt-1 text-xs text-slate-600">
            SPI-3 &amp; SPEI-3 calibrated on <strong>1996-2025</strong> NASA POWER
          </p>
          <p className="mt-1 text-[11px] text-slate-600">
            Latest month: {summary.latest_drought_period ?? "—"} (ENV-03/04)
          </p>
        </Card>

        <Card title="Satellite flood exposure" badge={<DataNatureBadge nature="observed" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {summary.districts_with_flood_exposure} / 64{" "}
            <span className="text-xs font-normal text-slate-600">districts</span>
          </p>
          <p className="mt-1 text-xs text-slate-600">
            FAO EVE dekadal cropland exposure (47 dekads)
          </p>
          <p className="mt-1 text-[11px] text-amber-800">
            Extent only — BWDB gauges (WATER-04) blocked
          </p>
        </Card>

        <Card title="Topsoil & coastal salinity" badge={<DataNatureBadge nature="estimated" />}>
          <p className="font-mono text-2xl font-bold text-slate-900">
            {summary.districts_with_soil_profiles} / 64{" "}
            <span className="text-xs font-normal text-slate-600">SoilGrids 2.0</span>
          </p>
          <p className="mt-1 text-xs font-semibold text-red-700">
            Salinity (ECe): NULL / BLOCKED (SRDI)
          </p>
          <p className="mt-1 text-[11px] text-slate-600">LAND-02 partial · ENV-05 blocked</p>
        </Card>
      </div>

      {/* Blocked Agency Data Disclosures */}
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950">
        <p className="font-semibold">Hydrological &amp; soil data boundaries (honest disclosures)</p>
        <ul className="mt-1 list-disc space-y-1 pl-5">
          {summary.data_gap_notices.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      </div>

      {/* Pilot Chips & Controls */}
      <div className="rounded-lg border border-slate-200 bg-surface p-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-slate-700">Pilot districts:</span>
          {summary.pilot_districts.map((p) => {
            const fmt = formatPlaceName(p.admin_name_en, p.admin_name_bn);
            const active = selectedDistrict === p.admin_code;
            return (
              <button
                key={p.admin_code}
                type="button"
                onClick={() => setSelectedDistrict(p.admin_code)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                  active
                    ? "bg-brand-700 text-white"
                    : "border border-slate-300 bg-slate-50 text-slate-800 hover:bg-slate-100"
                }`}
              >
                {fmt.label} · {p.agro_regime}
              </button>
            );
          })}
        </div>

        <div className="mt-3 flex flex-wrap items-end gap-4">
          <div className="min-w-0 max-w-full">
            <label htmlFor="water-district" className="block text-xs font-semibold text-slate-700">
              District (all 64 COD-AB districts)
            </label>
            <select
              id="water-district"
              value={selectedDistrict}
              onChange={(e) => setSelectedDistrict(e.target.value)}
              className="mt-1 w-full max-w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900 sm:w-auto"
            >
              {districts.map((d) => {
                const fmt = formatPlaceName(d.name_en, d.name_bn);
                return (
                  <option key={d.code} value={d.code}>
                    {fmt.label} ({d.code})
                  </option>
                );
              })}
            </select>
          </div>

          <div className="min-w-0 max-w-full">
            <label htmlFor="water-crop" className="block text-xs font-semibold text-slate-700">
              Rice season (FAO-56 Kc)
            </label>
            <select
              id="water-crop"
              value={selectedCrop}
              onChange={(e) => setSelectedCrop(e.target.value)}
              className="mt-1 w-full max-w-full rounded-md border border-slate-300 bg-surface px-2.5 py-1.5 text-sm text-slate-900 sm:w-auto"
            >
              <option value="rice_boro">Boro rice (Dec–May, irrigated dry season)</option>
              <option value="rice_aman">Aman rice (Jul–Nov, monsoon)</option>
              <option value="rice_aus">Aus rice (Apr–Aug, pre-monsoon)</option>
            </select>
          </div>

          {latestSeasonal && (
            <div className="ml-auto rounded bg-slate-50 px-3 py-1.5 text-xs">
              <span className="text-slate-600">
                Latest seasonal volume ({latestSeasonal.period_label}):{" "}
              </span>
              <strong className="font-mono text-brand-800">
                {latestSeasonal.irrigation_volume_mcm != null
                  ? `${latestSeasonal.irrigation_volume_mcm.toFixed(1)} million m³`
                  : "Area NULL"}
              </strong>
            </div>
          )}
        </div>
      </div>

      {/* Charts Grid */}
      {isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-surface p-8 text-center text-sm text-slate-600">
          Loading FAO-56 water balance, drought, flood, and soil data for {districtLabel}…
        </div>
      ) : (
        <>
          <div className="grid gap-6 xl:grid-cols-2">
            <ProvenanceChart
              testId="water-irrigation-chart"
              title={`FAO-56 Crop Water & Irrigation Demand — ${districtLabel}`}
              subtitle={`Seasonal ETc vs. effective rainfall & gross irrigation (η=${summary.irrigation_efficiency})`}
              unit="mm / season"
              natures={["estimated"]}
              citation={
                summary.water_citation ??
                "Derived from NASA POWER (1996-2025) & BRRI/BBS rice area via FAO-56."
              }
              note="Uses documented conveyance/application efficiency η=0.60; BADC minor-irrigation survey remains an agency gap."
              option={waterOption}
            />

            <ProvenanceChart
              testId="water-drought-chart"
              title={`30-Year Baseline Drought Indices (SPI-3 / SPEI-3) — ${districtLabel}`}
              subtitle={`2018–2025 monthly trajectory · Heat-stress months (Tmax > 35°C): ${heatMonthsRecent} · Peak Tmax: ${peakTmax?.toFixed(1) ?? "—"}°C`}
              unit="standardized Z-score (1)"
              natures={["estimated"]}
              citation={
                summary.water_citation ??
                "NASA POWER 1996-2025 (30-year calendar-month-conditioned Weibull normal quantiles)."
              }
              note="Values ≤ -1.0 indicate moderate drought; ≤ -1.5 severe drought; ≤ -2.0 extreme drought."
              option={droughtOption}
            />
          </div>

          <div className="grid gap-6 xl:grid-cols-2">
            <ProvenanceChart
              testId="water-flood-chart"
              title={`Satellite-Observed Flood Exposure (FAO EVE) — ${districtLabel}`}
              subtitle={`Dekadal total & cropland flood exposure (${hazards.length} dekads)`}
              unit="ha"
              natures={["observed"]}
              citation={summary.flood_citation ?? "FAO Satellite-Observed Flood Exposure via HDX (CC BY 4.0)"}
              note="Measures satellite-observed flood extent exposure ONLY — NOT hydraulic flood depth or BWDB river gauge stage."
              option={floodOption}
            />

            {/* SoilGrids 2.0 Topsoil & Preliminary Suitability Card */}
            <section
              data-testid="soil-profile-card"
              className="flex flex-col rounded-lg border border-slate-200 bg-surface p-4 shadow-sm"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Topsoil profile (0–30 cm) &amp; rice suitability — {districtLabel}
                  </h3>
                  <p className="text-xs text-slate-600">
                    ISRIC SoilGrids 2.0 depth-weighted topsoil (LAND-02 partial, LAND-04)
                  </p>
                </div>
                <DataNatureBadge nature="estimated" />
              </div>

              {soil ? (
                <>
                  <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                    <div className="rounded bg-slate-50 p-2.5 text-xs">
                      <span className="text-slate-600">Soil pH (H₂O)</span>
                      <p className="font-mono text-base font-bold text-slate-900">
                        {soil.ph_h2o != null ? soil.ph_h2o.toFixed(2) : "NULL"}
                      </p>
                    </div>
                    <div className="rounded bg-slate-50 p-2.5 text-xs">
                      <span className="text-slate-600">Organic carbon (SOC)</span>
                      <p className="font-mono text-base font-bold text-slate-900">
                        {soil.soc_g_kg != null ? `${soil.soc_g_kg.toFixed(1)} g/kg` : "NULL"}
                      </p>
                    </div>
                    <div className="rounded bg-slate-50 p-2.5 text-xs">
                      <span className="text-slate-600">Bulk density</span>
                      <p className="font-mono text-base font-bold text-slate-900">
                        {soil.bulk_density_kg_dm3 != null
                          ? `${soil.bulk_density_kg_dm3.toFixed(2)} kg/dm³`
                          : "NULL"}
                      </p>
                    </div>
                    <div className="rounded bg-slate-50 p-2.5 text-xs">
                      <span className="text-slate-600">Clay fraction</span>
                      <p className="font-mono text-base font-bold text-slate-900">
                        {soil.clay_pct != null ? `${soil.clay_pct.toFixed(1)}%` : "NULL"}
                      </p>
                    </div>
                    <div className="rounded bg-slate-50 p-2.5 text-xs">
                      <span className="text-slate-600">Silt / Sand</span>
                      <p className="font-mono text-sm font-bold text-slate-900">
                        {soil.silt_pct != null ? `${soil.silt_pct.toFixed(0)}%` : "NULL"} /{" "}
                        {soil.sand_pct != null ? `${soil.sand_pct.toFixed(0)}%` : "NULL"}
                      </p>
                    </div>
                    <div
                      data-testid="salinity-blocked-box"
                      className="rounded border border-red-200 bg-red-50 p-2.5 text-xs"
                    >
                      <span className="font-semibold text-red-900">Salinity (ECe, dS/m)</span>
                      <p className="font-mono text-sm font-bold text-red-800">
                        {soil.salinity_ec_ds_m ?? "NULL (BLOCKED)"}
                      </p>
                      <p className="text-[10px] text-red-700">Pending SRDI agreement</p>
                    </div>
                  </div>

                  <div className="mt-4">
                    <p className="text-xs font-semibold text-slate-700">
                      Preliminary topsoil rice suitability (salinity excluded):
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-2">
                      {(
                        [
                          ["Boro", soil.suitability_boro],
                          ["Aman", soil.suitability_aman],
                          ["Aus", soil.suitability_aus],
                        ] as const
                      ).map(([season, cls]) => (
                        <span
                          key={season}
                          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${SUITABILITY_STYLE[cls]}`}
                        >
                          {season}: {cls.replace("_", " ")}
                        </span>
                      ))}
                    </div>
                  </div>

                  {soil.suitability_notes && (
                    <p className="mt-3 rounded border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-950">
                      {soil.suitability_notes}
                    </p>
                  )}

                  <footer className="mt-auto border-t border-slate-100 pt-2 text-[11px] text-slate-600">
                    <span className="font-semibold text-slate-700">Source:</span>{" "}
                    {soil.citation ?? summary.soil_citation ?? "ISRIC SoilGrids 2.0 (CC BY 4.0)"}
                  </footer>
                </>
              ) : (
                <p className="py-8 text-center text-sm text-slate-600">
                  No soil profile loaded for {districtLabel}.
                </p>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
