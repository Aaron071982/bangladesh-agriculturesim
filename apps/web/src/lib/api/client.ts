import type { z } from "zod";

import { errorResponseSchema } from "./schemas";

export type ApiFailureKind = "unreachable" | "http" | "invalid_response";

export interface ApiFailure {
  ok: false;
  kind: ApiFailureKind;
  status: number | null;
  code: string;
  message: string;
  requestId: string | null;
}

export interface ApiSuccess<T> {
  ok: true;
  data: T;
}

export type ApiResult<T> = ApiSuccess<T> | ApiFailure;

export function apiBaseUrl(): string {
  return (process.env.API_INTERNAL_URL ?? "http://localhost:8000").replace(/\/$/, "");
}

function serverApiHeaders(): Record<string, string> {
  const headers: Record<string, string> = { accept: "application/json" };
  const token = process.env.INTERNAL_ACCESS_TOKEN?.trim();
  if (token) headers.authorization = `Bearer ${token}`;
  return headers;
}

/**
 * Server-side fetch against the versioned API. Never throws: callers must handle failure
 * explicitly so the UI can show a clear error instead of empty or zero-filled values.
 */
export async function apiGet<S extends z.ZodTypeAny>(
  path: string,
  schema: S,
  init?: { fetchImpl?: typeof fetch; baseUrl?: string },
): Promise<ApiResult<z.infer<S>>> {
  const url = `${init?.baseUrl ?? apiBaseUrl()}/api/v1${path}`;
  const doFetch = init?.fetchImpl ?? fetch;
  let res: Response;
  try {
    res = await doFetch(url, { cache: "no-store", headers: serverApiHeaders() });
  } catch (err) {
    return {
      ok: false,
      kind: "unreachable",
      status: null,
      code: "api_unreachable",
      message: `The API could not be reached (${err instanceof Error ? err.message : String(err)}).`,
      requestId: null,
    };
  }

  let body: unknown;
  try {
    body = await res.json();
  } catch {
    body = undefined;
  }

  if (!res.ok) {
    const parsed = errorResponseSchema.safeParse(body);
    // Readiness returns 503 with a normal envelope; let the caller's schema decide.
    if (!parsed.success) {
      const asData = schema.safeParse(body);
      if (asData.success) return { ok: true, data: asData.data };
    }
    return {
      ok: false,
      kind: "http",
      status: res.status,
      code: parsed.success ? parsed.data.error.code : "http_error",
      message: parsed.success ? parsed.data.error.message : `HTTP ${res.status}`,
      requestId: parsed.success ? parsed.data.error.request_id : res.headers.get("x-request-id"),
    };
  }

  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    return {
      ok: false,
      kind: "invalid_response",
      status: res.status,
      code: "invalid_response",
      message: "The API returned data that does not match the expected contract.",
      requestId: res.headers.get("x-request-id"),
    };
  }
  return { ok: true, data: parsed.data };
}
