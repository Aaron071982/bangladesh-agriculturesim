/**
 * Pure choropleth classification & pilot-region presets for the interactive National Map.
 * Never fabricates missing observations: NULL values are always rendered in neutral warm stone.
 */
import type { AlertsSummary, DataNature, TimelineSeries } from "@/lib/api/schemas";

import type { MapChoroplethSpec } from "./types";

export type ChoroplethMetricId =
  | "boundaries"
  | "yield"
  | "production"
  | "area"
  | "irrigation"
  | "drought"
  | "alerts";

export interface ChoroplethOption {
  id: ChoroplethMetricId;
  label: string;
  shortLabel: string;
  unit: string;
  dataNature: DataNature;
  supportsTimeline: boolean;
  sourceNote: string;
}

export const CHOROPLETH_OPTIONS: readonly ChoroplethOption[] = [
  {
    id: "boundaries",
    label: "Administrative boundaries",
    shortLabel: "Boundaries",
    unit: "ADM2",
    dataNature: "reference",
    supportsTimeline: false,
    sourceNote: "OCHA / BBS COD-AB administrative hierarchy",
  },
  {
    id: "yield",
    label: "Boro rice yield",
    shortLabel: "Boro yield",
    unit: "t/ha",
    dataNature: "observed",
    supportsTimeline: true,
    sourceNote: "BRRI / BBS Yearbooks (milled rice)",
  },
  {
    id: "production",
    label: "Boro production",
    shortLabel: "Production",
    unit: "kt",
    dataNature: "observed",
    supportsTimeline: true,
    sourceNote: "BRRI / BBS Yearbooks (milled rice)",
  },
  {
    id: "area",
    label: "Boro harvested area",
    shortLabel: "Area",
    unit: "kha",
    dataNature: "observed",
    supportsTimeline: true,
    sourceNote: "BRRI / BBS Yearbooks",
  },
  {
    id: "irrigation",
    label: "Est. irrigation demand",
    shortLabel: "Irrigation",
    unit: "Mm³",
    dataNature: "estimated",
    supportsTimeline: true,
    sourceNote: "FAO-56 crop water balance (NASA POWER)",
  },
  {
    id: "drought",
    label: "Drought stress (Min SPEI-3)",
    shortLabel: "Drought",
    unit: "SPEI-3",
    dataNature: "estimated",
    supportsTimeline: true,
    sourceNote: "NASA POWER 30-year standardized precipitation-evapotranspiration index",
  },
  {
    id: "alerts",
    label: "Early-warning alerts",
    shortLabel: "Alerts",
    unit: "active",
    dataNature: "estimated",
    supportsTimeline: false,
    sourceNote: "DSS-06 automated risk screening (drought, heat, flood, price, drift)",
  },
];

export interface PilotPreset {
  id: string;
  label: string;
  region: string;
  code: string | null;
  prefer3d?: boolean;
}

export const PILOT_PRESETS: readonly PilotPreset[] = [
  { id: "national", label: "National", region: "64 districts", code: null },
  { id: "naogaon", label: "Naogaon", region: "Barind rice bowl", code: "BD5064" },
  { id: "sunamganj", label: "Sunamganj", region: "Haor wetlands", code: "BD6090" },
  { id: "satkhira", label: "Satkhira", region: "Coastal delta", code: "BD4087" },
  { id: "bandarban", label: "Bandarban", region: "CHT 3D terrain", code: "BD2003", prefer3d: true },
];

export const NULL_FILL_COLOR = "#dcd6c7";

const EMERALD_RAMP = ["#dceae1", "#a9cfbb", "#6bad8e", "#2d7d5c", "#0f4632"] as const;
const TEAL_RAMP = ["#dcebe8", "#a4cec7", "#5ea99f", "#247c74", "#0e4b47"] as const;
const OLIVE_RAMP = ["#e8ead7", "#c4cc9a", "#8ea35a", "#567532", "#2b491c"] as const;
const WATER_RAMP = ["#e2e8ec", "#b3cbd9", "#72a4c2", "#34749c", "#154666"] as const;

function pickSequentialColor(
  value: number,
  breaks: readonly [number, number, number, number],
  ramp: readonly [string, string, string, string, string],
): string {
  if (value <= breaks[0]) return ramp[0];
  if (value <= breaks[1]) return ramp[1];
  if (value <= breaks[2]) return ramp[2];
  if (value <= breaks[3]) return ramp[3];
  return ramp[4];
}

function buildSequentialSpec(
  option: ChoroplethOption,
  periodLabel: string,
  valuesByCode: Record<string, number | null>,
  ramp: readonly [string, string, string, string, string],
  breaks: readonly [number, number, number, number],
  format: (v: number) => string,
): MapChoroplethSpec {
  const colorByCode: Record<string, string> = {};
  const formattedByCode: Record<string, string> = {};
  for (const [code, val] of Object.entries(valuesByCode)) {
    if (val === null || !Number.isFinite(val)) {
      colorByCode[code] = NULL_FILL_COLOR;
      formattedByCode[code] = "NULL";
    } else {
      colorByCode[code] = pickSequentialColor(val, breaks, ramp);
      formattedByCode[code] = `${format(val)} ${option.unit}`;
    }
  }
  return {
    metricId: option.id,
    metricLabel: option.label,
    unit: option.unit,
    periodLabel,
    dataNature: option.dataNature,
    colorByCode,
    valueByCode: valuesByCode,
    formattedByCode,
    stops: [
      { label: `≤ ${format(breaks[0])}`, color: ramp[0] },
      { label: `${format(breaks[0])}–${format(breaks[1])}`, color: ramp[1] },
      { label: `${format(breaks[1])}–${format(breaks[2])}`, color: ramp[2] },
      { label: `${format(breaks[2])}–${format(breaks[3])}`, color: ramp[3] },
      { label: `> ${format(breaks[3])}`, color: ramp[4] },
    ],
    sourceNote: option.sourceNote,
  };
}

export function buildChoroplethSpec(
  metricId: ChoroplethMetricId,
  timeline: TimelineSeries | null,
  yearIndex: number,
  alerts: AlertsSummary | null,
): MapChoroplethSpec | null {
  if (metricId === "boundaries") return null;
  const option = CHOROPLETH_OPTIONS.find((o) => o.id === metricId);
  if (!option) return null;

  if (metricId === "alerts") {
    if (!alerts) return null;
    const scoreByCode: Record<string, number> = {};
    const countByCode: Record<string, number> = {};
    for (const a of alerts.alerts) {
      if (!a.admin_code) continue;
      countByCode[a.admin_code] = (countByCode[a.admin_code] ?? 0) + 1;
      const sevWeight = a.severity === "critical" ? 3 : a.severity === "warning" ? 2 : 1;
      scoreByCode[a.admin_code] = Math.max(scoreByCode[a.admin_code] ?? 0, sevWeight);
    }
    const colorByCode: Record<string, string> = {};
    const valueByCode: Record<string, number | null> = {};
    const formattedByCode: Record<string, string> = {};
    for (const [code, score] of Object.entries(scoreByCode)) {
      const count = countByCode[code] ?? 0;
      valueByCode[code] = count;
      formattedByCode[code] = `${count} alert${count === 1 ? "" : "s"}`;
      colorByCode[code] = score >= 3 ? "#b81d33" : score === 2 ? "#c96a1b" : "#d4a63a";
    }
    return {
      metricId: option.id,
      metricLabel: option.label,
      unit: option.unit,
      periodLabel: "Current screening",
      dataNature: option.dataNature,
      colorByCode,
      valueByCode,
      formattedByCode,
      stops: [
        { label: "No active alert", color: "#e8e3d7" },
        { label: "Advisory", color: "#d4a63a" },
        { label: "Warning", color: "#c96a1b" },
        { label: "Critical", color: "#b81d33" },
      ],
      sourceNote: option.sourceNote,
    };
  }

  if (!timeline || timeline.years.length === 0) return null;
  const clampedIdx = Math.max(0, Math.min(yearIndex, timeline.years.length - 1));
  const year = timeline.years[clampedIdx];
  if (!year) return null;

  const values: Record<string, number | null> = {};
  for (const pt of year.top_districts) {
    if (metricId === "yield") {
      values[pt.admin_code] = pt.yield_t_ha;
    } else if (metricId === "production") {
      values[pt.admin_code] = pt.production_mt !== null ? pt.production_mt / 1000 : null;
    } else if (metricId === "area") {
      values[pt.admin_code] = pt.area_ha !== null ? pt.area_ha / 1000 : null;
    } else if (metricId === "irrigation") {
      values[pt.admin_code] = pt.irrigation_volume_mcm;
    } else if (metricId === "drought") {
      values[pt.admin_code] = pt.min_spei3;
    }
  }

  if (metricId === "yield") {
    return buildSequentialSpec(
      option,
      year.period_label,
      values,
      EMERALD_RAMP,
      [3.4, 3.9, 4.3, 4.7],
      (v) => v.toFixed(2),
    );
  }
  if (metricId === "production") {
    return buildSequentialSpec(
      option,
      year.period_label,
      values,
      TEAL_RAMP,
      [120, 250, 420, 650],
      (v) => Math.round(v).toLocaleString(),
    );
  }
  if (metricId === "area") {
    return buildSequentialSpec(
      option,
      year.period_label,
      values,
      OLIVE_RAMP,
      [30, 65, 105, 160],
      (v) => v.toFixed(0),
    );
  }
  if (metricId === "irrigation") {
    return buildSequentialSpec(
      option,
      year.period_label,
      values,
      WATER_RAMP,
      [120, 280, 480, 750],
      (v) => Math.round(v).toLocaleString(),
    );
  }
  if (metricId === "drought") {
    const colorByCode: Record<string, string> = {};
    const formattedByCode: Record<string, string> = {};
    for (const [code, val] of Object.entries(values)) {
      if (val === null || !Number.isFinite(val)) {
        colorByCode[code] = NULL_FILL_COLOR;
        formattedByCode[code] = "NULL";
      } else {
        formattedByCode[code] = val.toFixed(2);
        if (val <= -1.5) colorByCode[code] = "#a8332a";
        else if (val <= -1.0) colorByCode[code] = "#d17134";
        else if (val <= -0.5) colorByCode[code] = "#e0b354";
        else if (val <= 0.5) colorByCode[code] = "#d8e0cf";
        else colorByCode[code] = "#3d856a";
      }
    }
    return {
      metricId: option.id,
      metricLabel: option.label,
      unit: option.unit,
      periodLabel: year.period_label,
      dataNature: option.dataNature,
      colorByCode,
      valueByCode: values,
      formattedByCode,
      stops: [
        { label: "≤ -1.5 (Severe)", color: "#a8332a" },
        { label: "-1.5 to -1.0", color: "#d17134" },
        { label: "-1.0 to -0.5", color: "#e0b354" },
        { label: "-0.5 to +0.5", color: "#d8e0cf" },
        { label: "> +0.5 (Wet)", color: "#3d856a" },
      ],
      sourceNote: option.sourceNote,
    };
  }
  return null;
}
