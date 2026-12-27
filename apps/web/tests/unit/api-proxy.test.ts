import { describe, expect, it } from "vitest";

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
