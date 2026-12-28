/**
 * Browser-side API client. Calls same-origin `/api/v1`, which the Next.js server rewrites to
 * the internal API. The browser never sends credentials; the Next.js server is the hop
 * that may attach INTERNAL_ACCESS_TOKEN. NEXT_PUBLIC_* must not grant access.
 */
import type { z } from "zod";

import type { ApiResult } from "./client";
import { errorResponseSchema } from "./schemas";

export function browserApiPath(path: string): string {
  return `/api/v1${path.startsWith("/") ? path : `/${path}`}`;
}

export async function browserGet<S extends z.ZodTypeAny>(
  path: string,
  schema: S,
  init?: { fetchImpl?: typeof fetch; signal?: AbortSignal },
): Promise<ApiResult<z.infer<S>>> {
  const doFetch = init?.fetchImpl ?? fetch;
  let res: Response;
  try {
    res = await doFetch(browserApiPath(path), {
      cache: "no-store",
      headers: { accept: "application/json" },
      signal: init?.signal,
    });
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

export async function browserPost<S extends z.ZodTypeAny>(
  path: string,
  payload: unknown,
  schema: S,
  init?: { fetchImpl?: typeof fetch; signal?: AbortSignal; headers?: Record<string, string> },
): Promise<ApiResult<z.infer<S>>> {
  const doFetch = init?.fetchImpl ?? fetch;
  let res: Response;
  try {
    res = await doFetch(browserApiPath(path), {
      method: "POST",
      cache: "no-store",
      headers: {
        accept: "application/json",
        "content-type": "application/json",
        ...(init?.headers ?? {}),
      },
      body: JSON.stringify(payload),
      signal: init?.signal,
    });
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
