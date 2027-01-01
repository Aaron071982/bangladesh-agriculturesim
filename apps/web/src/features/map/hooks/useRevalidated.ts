"use client";

import { useEffect, useState } from "react";
import type { z } from "zod";

import { browserGetRevalidated } from "@/lib/api/browser";

/** Answers kept in memory. They are painted at once, but always checked with the API again. */
const held = new Map<string, { etag: string | null; data: unknown }>();
const HELD_LIMIT = 60;

export function clearHeld(): void {
  held.clear();
}

function keep(path: string, etag: string | null, data: unknown): void {
  held.delete(path);
  held.set(path, { etag, data });
  const oldest = held.keys().next().value;
  if (held.size > HELD_LIMIT && oldest !== undefined) held.delete(oldest);
}

export interface Resource<T> {
  data: T | null;
  status: "idle" | "loading" | "ready" | "error";
  /** With status "ready": kept data is shown, but it could not be checked. */
  error: string | null;
}

/** The API itself says that the data may not be seen, or is gone. Anything else may pass. */
function isWithdrawn(status: number | null): boolean {
  return status !== null && status >= 400 && status < 500 && status !== 408 && status !== 429;
}

/** Loads `path`. An answer for an earlier path is never returned, however late it arrives. */
export function useRevalidated<T>(path: string | null, schema: z.ZodType<{ data: T }>): Resource<T> {
  const [answer, setAnswer] = useState<{ path: string; data: T | null; error: string | null } | null>(null);

  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    const kept = held.get(path);
    void browserGetRevalidated(path, schema, { etag: kept?.etag, signal: controller.signal }).then((res) => {
      if (controller.signal.aborted) return;
      const keptData = (kept?.data as T | undefined) ?? null;
      if ("notModified" in res) setAnswer({ path, data: keptData, error: null });
      else if (!res.ok) {
        const withdrawn = isWithdrawn(res.status);
        // What was kept for other paths came from the same publication or the same access.
        if (withdrawn) clearHeld();
        setAnswer({ path, data: withdrawn ? null : keptData, error: res.message });
      } else {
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
