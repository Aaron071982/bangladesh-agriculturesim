"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import type { z } from "zod";

import { browserGetRevalidated } from "@/lib/api/browser";

/** Answers kept in memory. They are painted at once, but always checked with the API again. */
const held = new Map<string, { etag: string | null; data: unknown }>();
const HELD_LIMIT = 60;

/** How often the API has refused access, and its last words. Nothing asked for before counts after. */
let refusals = { count: 0, message: "" };
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};
const currentRefusals = () => refusals;

export function clearHeld(): void {
  held.clear();
}

function refuse(message: string): void {
  clearHeld();
  refusals = { count: refusals.count + 1, message };
  listeners.forEach((listener) => listener());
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

interface Answer<T> {
  path: string;
  data: T | null;
  error: string | null;
  /** The count of refusals when it was asked for. */
  refusals: number;
}

/** Loads `path`. An answer for an earlier path is never returned, however late it arrives. */
export function useRevalidated<T>(path: string | null, schema: z.ZodType<{ data: T }>): Resource<T> {
  const [answer, setAnswer] = useState<Answer<T> | null>(null);
  const refused = useSyncExternalStore(subscribe, currentRefusals, currentRefusals);

  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    const kept = held.get(path);
    const asked = refusals.count;
    const settle = (data: T | null, error: string | null) => setAnswer({ path, data, error, refusals: asked });
    void browserGetRevalidated(path, schema, { etag: kept?.etag, signal: controller.signal }).then((res) => {
      if (controller.signal.aborted) return;
      const keptData = (kept?.data as T | undefined) ?? null;
      if (asked !== refusals.count) settle(null, refusals.message);
      else if ("notModified" in res) settle(keptData, null);
      else if (!res.ok) {
        // The address stays wrong or withdrawn for this resource; a refusal is about all of them.
        if (res.status === 401 || res.status === 403) refuse(res.message);
        else if (isWithdrawn(res.status)) clearHeld();
        settle(isWithdrawn(res.status) ? null : keptData, res.message);
      } else {
        keep(path, res.etag, res.data.data);
        settle(res.data.data, null);
      }
    });
    return () => controller.abort();
  }, [path, schema]);

  if (path === null) return { data: null, status: "idle", error: null };
  const current = answer?.path === path ? answer : null;
  if (current && current.refusals !== refused.count) return { data: null, status: "error", error: refused.message };
  const data = current?.data ?? (held.get(path)?.data as T | undefined) ?? null;
  const error = current?.error ?? null;
  return { data, error, status: data ? "ready" : error ? "error" : "loading" };
}
