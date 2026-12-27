import { describe, expect, it } from "vitest";

import { apiGet } from "@/lib/api/client";
import { envelope, readinessSchema } from "@/lib/api/schemas";

const meta = { request_id: "r1", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };

const respond =
  (status: number, body: unknown, headers: Record<string, string> = {}): typeof fetch =>
  async () =>
    new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

const schema = envelope(readinessSchema);
const opts = (fetchImpl: typeof fetch) => ({ fetchImpl, baseUrl: "http://api.test" });

describe("apiGet", () => {
  it("parses a valid envelope", async () => {
    const body = { data: { status: "ready", checks: [] }, meta };
    const r = await apiGet("/health/ready", schema, opts(respond(200, body)));
    expect(r).toEqual({ ok: true, data: body });
  });

  it("calls the versioned URL", async () => {
    let called = "";
    const f: typeof fetch = async (input) => {
      called = String(input);
      return new Response(JSON.stringify({ data: { status: "ready", checks: [] }, meta }), { status: 200 });
    };
    await apiGet("/health/ready", schema, opts(f));
    expect(called).toBe("http://api.test/api/v1/health/ready");
  });

  it("maps the standard error envelope", async () => {
    const body = { error: { code: "not_found", message: "Nope", details: [], request_id: "abc" } };
    const r = await apiGet("/x", schema, opts(respond(404, body)));
    expect(r).toMatchObject({ ok: false, kind: "http", status: 404, code: "not_found", message: "Nope", requestId: "abc" });
  });

  it("treats a 503 readiness envelope as data", async () => {
    const body = {
      data: { status: "not_ready", checks: [{ name: "database", status: "error", latency_ms: 1, detail: "down" }] },
      meta,
    };
    const r = await apiGet("/health/ready", schema, opts(respond(503, body)));
    expect(r.ok && r.data.data.status).toBe("not_ready");
  });

  it("reports an unreachable API without throwing", async () => {
    const f: typeof fetch = async () => {
      throw new TypeError("fetch failed");
    };
    const r = await apiGet("/x", schema, opts(f));
    expect(r).toMatchObject({ ok: false, kind: "unreachable", code: "api_unreachable" });
  });

  it("rejects responses that break the contract", async () => {
    const r = await apiGet("/x", schema, opts(respond(200, { data: { status: "maybe" }, meta })));
    expect(r).toMatchObject({ ok: false, kind: "invalid_response" });
  });

  it("attaches INTERNAL_ACCESS_TOKEN and ignores NEXT_PUBLIC_*", async () => {
    const prev = process.env.INTERNAL_ACCESS_TOKEN;
    const prevPublic = process.env.NEXT_PUBLIC_INTERNAL_ACCESS_TOKEN;
    process.env.INTERNAL_ACCESS_TOKEN = "server-secret";
    process.env.NEXT_PUBLIC_INTERNAL_ACCESS_TOKEN = "browser-leak";
    let authorization = "";
    const f: typeof fetch = async (_input, init) => {
      authorization = new Headers(init?.headers).get("authorization") ?? "";
      return new Response(JSON.stringify({ data: { status: "ready", checks: [] }, meta }), { status: 200 });
    };
    try {
      await apiGet("/health/ready", schema, opts(f));
      expect(authorization).toBe("Bearer server-secret");
    } finally {
      if (prev === undefined) delete process.env.INTERNAL_ACCESS_TOKEN;
      else process.env.INTERNAL_ACCESS_TOKEN = prev;
      if (prevPublic === undefined) delete process.env.NEXT_PUBLIC_INTERNAL_ACCESS_TOKEN;
      else process.env.NEXT_PUBLIC_INTERNAL_ACCESS_TOKEN = prevPublic;
    }
  });
});
