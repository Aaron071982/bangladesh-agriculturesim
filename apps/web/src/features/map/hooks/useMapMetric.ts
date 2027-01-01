"use client";

import { useEffect, useState } from "react";
import type { z } from "zod";

import { browserGetRevalidated } from "@/lib/api/browser";
import {
  envelope,
  mapMetricCatalogueSchema,
  mapMetricValuesSchema,
  type MapMetric,
  type MapMetricValues,
} from "@/lib/api/schemas";

import type { AdminMapLevel } from "../types";

/** Answers kept in memory. They are painted at once, but always checked with the API again. */
const held = new Map<string, { etag: string | null; data: unknown }>();
const HELD_LIMIT = 60;

export function clearHeldMetrics(): void {
  held.clear();
}

function keep(path: string, etag: string | null, data: unknown): void {
  held.delete(path);
  held.set(path, { etag, data });
  const oldest = held.keys().next().value;
  if (held.size > HELD_LIMIT && oldest !== undefined) held.delete(oldest);
}

interface Resource<T> {
  data: T | null;
  status: "idle" | "loading" | "ready" | "error";
  /** With status "ready": kept data is shown, but it could not be checked. */
  error: string | null;
}

/** Loads `path`. An answer for an earlier path is never returned, however late it arrives. */
function useRevalidated<T>(path: string | null, schema: z.ZodType<{ data: T }>): Resource<T> {
  const [answer, setAnswer] = useState<{ path: string; data: T | null; error: string | null } | null>(null);

  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    const kept = held.get(path);
    void browserGetRevalidated(path, schema, { etag: kept?.etag, signal: controller.signal }).then((res) => {
      if (controller.signal.aborted) return;
      const keptData = (kept?.data as T | undefined) ?? null;
      if ("notModified" in res) setAnswer({ path, data: keptData, error: null });
      else if (!res.ok) setAnswer({ path, data: keptData, error: res.message });
      else {
        keep(path, res.etag, res.data.data);
        setAnswer({ path, data: res.data.data, error: null });
      }
    });
    return () => controller.abort();
  }, [path, schema]);

  if (path === null) return { data: null, status: "idle", error: null };
  const current = answer?.path === path ? answer : null;
  const data = current?.data ?? (held.get(path)?.data as T | undefined) ?? null;
  const error = current?.error ?? null;
  return { data, error, status: data ? "ready" : error ? "error" : "loading" };
}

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
