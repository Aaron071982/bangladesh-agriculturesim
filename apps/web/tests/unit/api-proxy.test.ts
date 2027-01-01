import type { NextRequest } from "next/server";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import { GET } from "@/app/api/v1/[...path]/route";
import { proxyResponseHeaders, upstreamApiHeaders } from "@/lib/api/proxy";

const req = (headers: Record<string, string>) => ({
  headers: { get: (name: string) => headers[name] ?? headers[name.toLowerCase()] ?? null },
});

describe("upstreamApiHeaders", () => {
  it("forwards an incoming Authorization header", () => {
    const headers = upstreamApiHeaders(req({ authorization: "Bearer from-browser", accept: "application/json" }), {});
    expect(headers.authorization).toBe("Bearer from-browser");
  });

  it("attaches the server-only INTERNAL_ACCESS_TOKEN hop secret", () => {
    const headers = upstreamApiHeaders(req({ accept: "*/*" }), { INTERNAL_ACCESS_TOKEN: "server-hop" });
    expect(headers.authorization).toBe("Bearer server-hop");
  });

  it("never treats NEXT_PUBLIC_INTERNAL_ACCESS_TOKEN as authorization", () => {
    const headers = upstreamApiHeaders(req({ accept: "*/*" }), {
      NEXT_PUBLIC_INTERNAL_ACCESS_TOKEN: "leaked-to-browser",
    });
    expect(headers.authorization).toBeUndefined();
  });

  it("prefers the incoming header over the hop token", () => {
    const headers = upstreamApiHeaders(req({ authorization: "Bearer incoming" }), {
      INTERNAL_ACCESS_TOKEN: "server-hop",
    });
    expect(headers.authorization).toBe("Bearer incoming");
  });
});

describe("proxyResponseHeaders", () => {
  it("defaults missing cache headers to private, no-store", () => {
    const headers = proxyResponseHeaders(new Response(null, { status: 401 }));
    expect(headers.get("Cache-Control")).toBe("private, no-store");
  });

  it("copies audience, type and WWW-Authenticate from upstream", () => {
    const headers = proxyResponseHeaders(
      new Response(null, {
        status: 401,
        headers: {
          "cache-control": "private, no-store",
          "x-spatial-audience": "internal",
          "www-authenticate": "Bearer",
          "content-type": "application/json",
        },
      }),
    );
    expect(headers.get("X-Spatial-Audience")).toBe("internal");
    expect(headers.get("WWW-Authenticate")).toBe("Bearer");
    expect(headers.get("Content-Type")).toBe("application/json");
  });
});

describe("conditional requests", () => {
  const body = '{"data":1}';
  let api: Server;

  beforeAll(async () => {
    api = createServer((req, res) => {
      const headers = { ETag: 'W/"new"', "Cache-Control": "private, no-cache" };
      if (req.headers["if-none-match"] === 'W/"new"') res.writeHead(304, headers).end();
      else res.writeHead(200, { ...headers, "Content-Type": "application/json" }).end(body);
    });
    await new Promise<void>((done) => api.listen(0, "127.0.0.1", done));
    vi.stubEnv("API_INTERNAL_URL", `http://127.0.0.1:${(api.address() as AddressInfo).port}`);
  });
  afterAll(() => {
    vi.unstubAllEnvs();
    api.close();
  });

  const get = (etag: string) => {
    const request = {
      headers: new Headers({ "if-none-match": etag }),
      nextUrl: new URL("http://web/api/v1/map/metrics"),
    } as unknown as NextRequest;
    return GET(request, { params: Promise.resolve({ path: ["map", "metrics"] }) });
  };

  it("passes an unchanged answer on as 304 with its ETag and no body", async () => {
    const res = await get('W/"new"');
    expect(res.status).toBe(304);
    expect(await res.text()).toBe("");
    expect(res.headers.get("ETag")).toBe('W/"new"');
  });

  it("returns the new body and ETag when the data changed", async () => {
    const res = await get('W/"old"');
    expect(res.status).toBe(200);
    expect(await res.text()).toBe(body);
    expect(res.headers.get("ETag")).toBe('W/"new"');
  });
});
