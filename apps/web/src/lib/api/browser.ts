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

interface RequestOptions {
  fetchImpl?: typeof fetch;
  signal?: AbortSignal;
}

async function send(path: string, init: RequestInit, fetchImpl?: typeof fetch) {
  try {
    return await (fetchImpl ?? fetch)(browserApiPath(path), { cache: "no-store", ...init });
  } catch (err) {
    return {
      ok: false as const,
      kind: "unreachable" as const,
      status: null,
      code: "api_unreachable",
      message: `The API could not be reached (${err instanceof Error ? err.message : String(err)}).`,
      requestId: null,
    };
  }
}

async function read<S extends z.ZodTypeAny>(res: Response, schema: S): Promise<ApiResult<z.infer<S>>> {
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

export async function browserGet<S extends z.ZodTypeAny>(
  path: string,
  schema: S,
  init?: RequestOptions,
): Promise<ApiResult<z.infer<S>>> {
  const res = await send(
    path,
    { headers: { accept: "application/json" }, signal: init?.signal },
    init?.fetchImpl,
  );
  return res instanceof Response ? read(res, schema) : res;
}

/**
 * GET that asks whether a kept answer is still current. The `no-store` policy of this app keeps
 * the browser from doing so itself, so the caller holds the data and its ETag.
 */
export async function browserGetRevalidated<S extends z.ZodTypeAny>(
  path: string,
  schema: S,
  init: RequestOptions & { etag?: string | null },
): Promise<
  | { notModified: true }
  | Exclude<ApiResult<z.infer<S>>, { ok: true }>
  | { ok: true; data: z.infer<S>; etag: string | null }
> {
  const headers: Record<string, string> = { accept: "application/json" };
  if (init.etag) headers["if-none-match"] = init.etag;
  const res = await send(path, { headers, signal: init.signal }, init.fetchImpl);
  if (!(res instanceof Response)) return res;
  if (res.status === 304) return { notModified: true };
  const result = await read(res, schema);
  return result.ok ? { ...result, etag: res.headers.get("etag") } : result;
}

export async function browserPost<S extends z.ZodTypeAny>(
  path: string,
  payload: unknown,
  schema: S,
  init?: RequestOptions & { headers?: Record<string, string> },
): Promise<ApiResult<z.infer<S>>> {
  const res = await send(
    path,
    {
      method: "POST",
      headers: {
        accept: "application/json",
        "content-type": "application/json",
        ...(init?.headers ?? {}),
      },
      body: JSON.stringify(payload),
      signal: init?.signal,
    },
    init?.fetchImpl,
  );
  return res instanceof Response ? read(res, schema) : res;
}
