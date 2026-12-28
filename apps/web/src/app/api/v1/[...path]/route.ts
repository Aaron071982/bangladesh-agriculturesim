import type { NextRequest } from "next/server";

import { apiBaseUrl } from "@/lib/api/client";
import { proxyResponseHeaders, upstreamApiHeaders } from "@/lib/api/proxy";

export const dynamic = "force-dynamic";

/**
 * Same-origin proxy to the versioned API for browser map tiles and search.
 *
 * Trust boundary: the API enforces audience and, when configured, Bearer auth.
 * This route forwards `Authorization` or, on the server only, attaches
 * `INTERNAL_ACCESS_TOKEN`. That makes the Next.js process a trusted hop.
 * `NEXT_PUBLIC_*` is never consulted. Do not bind this process to a shared
 * network: anyone who can reach it inherits the hop token.
 */
async function proxy(
  request: NextRequest,
  path: string[],
  method: "GET" | "HEAD" | "POST",
): Promise<Response> {
  if (method === "POST" && path[0] !== "scenarios") {
    return Response.json(
      {
        error: {
          code: "method_not_allowed",
          message: "POST is permitted only on scenario laboratory routes.",
          details: [],
          request_id: null,
        },
      },
      { status: 405, headers: { "Cache-Control": "private, no-store" } },
    );
  }
  const target = new URL(`/api/v1/${path.map(encodeURIComponent).join("/")}`, `${apiBaseUrl()}/`);
  target.search = request.nextUrl.search;
  let upstream: Response;
  try {
    const body = method === "POST" ? await request.text() : undefined;
    upstream = await fetch(target, {
      method,
      cache: "no-store",
      headers: upstreamApiHeaders(request),
      body,
    });
  } catch (err) {
    return Response.json(
      {
        error: {
          code: "api_unreachable",
          message: `The API could not be reached (${err instanceof Error ? err.message : String(err)}).`,
          details: [],
          request_id: null,
        },
      },
      { status: 502, headers: { "Cache-Control": "private, no-store" } },
    );
  }
  return new Response(method === "HEAD" ? null : upstream.body, {
    status: upstream.status,
    headers: proxyResponseHeaders(upstream),
  });
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  return proxy(request, path, "GET");
}

export async function HEAD(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  return proxy(request, path, "HEAD");
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  return proxy(request, path, "POST");
}
