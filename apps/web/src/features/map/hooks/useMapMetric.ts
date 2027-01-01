"use client";

import {
  envelope,
  mapMetricCatalogueSchema,
  mapMetricValuesSchema,
  type MapMetric,
  type MapMetricValues,
} from "@/lib/api/schemas";

import type { AdminMapLevel } from "../types";
import { useRevalidated, type Resource } from "./useRevalidated";

const catalogueEnvelope = envelope(mapMetricCatalogueSchema);
const valuesEnvelope = envelope(mapMetricValuesSchema);

/** The metrics the map can be coloured by. Nothing is loaded until `boundaryVersion` is known. */
export function useMetricCatalogue(boundaryVersion: string | null): Resource<{ metrics: MapMetric[] }> {
  return useRevalidated(
    boundaryVersion && `/map/metrics?${new URLSearchParams({ boundary_version: boundaryVersion })}`,
    catalogueEnvelope,
  );
}

export function useMapMetric(
  metricId: string | null,
  level: AdminMapLevel,
  period: string | null,
  boundaryVersion: string | null,
): {
  values: Record<string, number | null> | null;
  meta: MapMetricValues | null;
  /** Identifies the data shown: boundary version, metric, level and period. */
  key: string;
  status: Resource<unknown>["status"];
  error: string | null;
} {
  const query = new URLSearchParams({ level, ...(period && { period }), boundary_version: boundaryVersion ?? "" });
  const path = metricId && boundaryVersion ? `/map/metrics/${encodeURIComponent(metricId)}?${query}` : null;
  const { data, status, error } = useRevalidated(path, valuesEnvelope);
  return {
    values: data?.values ?? null,
    meta: data,
    key: [boundaryVersion, metricId, level, period ?? "latest"].join("|"),
    status,
    error,
  };
}
