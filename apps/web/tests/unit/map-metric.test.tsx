import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { resolveLevel } from "@/features/map/hooks/mapLevel";
import { useMapMetric } from "@/features/map/hooks/useMapMetric";
import { clearHeld } from "@/features/map/hooks/useRevalidated";
import type { AdminMapLevel } from "@/features/map/types";

const meta = { request_id: "r", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };
type Args = { metric: string | null; level: AdminMapLevel; period: string | null; bv: string };
type Call = { url: string; headers: Headers; respond: (r: Response) => void };

const body = (metric: string, value: number, bv = "v1") => ({
  data: {
    metric_id: metric,
    boundary_version: bv,
    level: "district",
    period: "2023-24",
    available_periods: ["2023-24"],
    unit: "t/ha",
    data_nature: "observed",
    dataset_slug: "rice",
    citation: null,
    is_demo: false,
    values: { A: value },
    null_reasons: {},
  },
  meta,
});
const ok = (data: unknown, etag: string) =>
  new Response(JSON.stringify(data), { status: 200, headers: { "content-type": "application/json", etag } });

describe("useMapMetric", () => {
  let calls: Call[];
  beforeEach(() => {
    clearHeld();
    calls = [];
    // Abort is ignored on purpose: a late answer must be dropped even if it still arrives.
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (url: string, init: RequestInit) =>
          new Promise<Response>((respond) => {
            calls.push({ url, headers: new Headers(init.headers), respond });
          }),
      ),
    );
  });

  const mount = (initialProps: Args) =>
    renderHook((p: Args) => useMapMetric(p.metric, p.level, p.period, p.bv), { initialProps });
  const first: Args = { metric: "boro_yield", level: "district", period: null, bv: "v1" };

  it("asks for the metric, level, period and boundary version", async () => {
    const { result } = mount({ ...first, period: "2020-21" });
    expect(result.current.status).toBe("loading");
    const url = new URL(calls[0]!.url, "http://x");
    expect(url.pathname).toBe("/api/v1/map/metrics/boro_yield");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      level: "district",
      period: "2020-21",
      boundary_version: "v1",
    });
    calls[0]!.respond(ok(body("boro_yield", 4), '"a"'));
    await waitFor(() => expect(result.current.status).toBe("ready"));
    expect(result.current.values).toEqual({ A: 4 });
  });

  it.each([
    ["metric", { metric: "spei3" }],
    ["boundary version", { bv: "v2" }],
    ["period", { period: "2011-12" }],
  ])("drops a slow answer after the %s changed", async (_name, change) => {
    const { result, rerender } = mount(first);
    rerender({ ...first, ...change });
    calls[1]!.respond(ok(body("second", 2), '"b"'));
    await waitFor(() => expect(result.current.values).toEqual({ A: 2 }));
    calls[0]!.respond(ok(body("first", 1), '"a"'));
    await new Promise((r) => setTimeout(r, 20));
    expect(result.current.values).toEqual({ A: 2 });
  });

  it("paints a kept value at once, asks again, and keeps it on 304", async () => {
    const { result, rerender } = mount(first);
    calls[0]!.respond(ok(body("boro_yield", 4), 'W/"a"'));
    await waitFor(() => expect(result.current.status).toBe("ready"));
    rerender({ ...first, metric: "spei3" });
    expect(result.current.values).toBeNull();
    rerender(first);
    expect(result.current.values).toEqual({ A: 4 });
    const again = calls.at(-1)!;
    expect(again.headers.get("if-none-match")).toBe('W/"a"');
    again.respond(new Response(null, { status: 304 }));
    await new Promise((r) => setTimeout(r, 20));
    expect(result.current).toMatchObject({ status: "ready", values: { A: 4 }, error: null });
  });

  it.each([401, 403, 404])("drops kept values when the API answers %i", async (status) => {
    const { result, rerender } = mount(first);
    calls[0]!.respond(ok(body("boro_yield", 4), '"a"'));
    await waitFor(() => expect(result.current.status).toBe("ready"));
    rerender({ ...first, metric: null });
    rerender(first);
    calls.at(-1)!.respond(new Response("{}", { status }));
    await waitFor(() => expect(result.current).toMatchObject({ status: "error", values: null }));
    rerender({ ...first, metric: null });
    rerender(first);
    expect(result.current).toMatchObject({ values: null });
  });

  it("clears every open view when access ends, and no late answer brings one back", async () => {
    const open = mount(first);
    calls[0]!.respond(ok(body("boro_yield", 4), '"a"'));
    await waitFor(() => expect(open.result.current.status).toBe("ready"));
    const late = mount({ ...first, metric: "spei3" });
    const denied = mount({ ...first, metric: "flood" });
    calls[2]!.respond(new Response("{}", { status: 403 }));
    await waitFor(() => expect(denied.result.current.status).toBe("error"));
    expect(open.result.current).toMatchObject({ status: "error", values: null });
    calls[1]!.respond(ok(body("spei3", 9), '"b"'));
    await waitFor(() => expect(late.result.current.status).toBe("error"));
    expect(late.result.current.values).toBeNull();
    expect(calls).toHaveLength(3);
  });

  it("does not clear other views because one thing is missing", async () => {
    const open = mount(first);
    calls[0]!.respond(ok(body("boro_yield", 4), '"a"'));
    await waitFor(() => expect(open.result.current.status).toBe("ready"));
    const missing = mount({ ...first, metric: "nope" });
    calls[1]!.respond(new Response("{}", { status: 404 }));
    await waitFor(() => expect(missing.result.current.status).toBe("error"));
    expect(open.result.current).toMatchObject({ status: "ready", values: { A: 4 } });
  });

  it("keeps values, with the error, when the API is down", async () => {
    const { result, rerender } = mount(first);
    calls[0]!.respond(ok(body("boro_yield", 4), '"a"'));
    await waitFor(() => expect(result.current.status).toBe("ready"));
    rerender({ ...first, metric: null });
    rerender(first);
    calls.at(-1)!.respond(new Response("{}", { status: 503 }));
    await waitFor(() => expect(result.current.error).toContain("503"));
    expect(result.current.values).toEqual({ A: 4 });
  });

  it("repaints when the kept value has changed", async () => {
    const { result, rerender } = mount(first);
    calls[0]!.respond(ok(body("boro_yield", 4), '"a"'));
    await waitFor(() => expect(result.current.status).toBe("ready"));
    rerender({ ...first, metric: null });
    rerender(first);
    calls.at(-1)!.respond(ok(body("boro_yield", 5), '"b"'));
    await waitFor(() => expect(result.current.values).toEqual({ A: 5 }));
  });

  it("reports an error, and is idle without a metric", async () => {
    const { result, rerender } = mount(first);
    calls[0]!.respond(new Response("{}", { status: 503 }));
    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toContain("503");
    rerender({ ...first, metric: null });
    expect(result.current).toMatchObject({ status: "idle", values: null, error: null });
  });
});

describe("resolveLevel", () => {
  it("follows the zoom", () => {
    expect(resolveLevel({ manual: null, zoom: 4.5, levels: null })).toBe("division");
    expect(resolveLevel({ manual: null, zoom: 6, levels: null })).toBe("district");
    expect(resolveLevel({ manual: null, zoom: 10, levels: null })).toBe("upazila");
  });

  it("skips levels the metric has no data for", () => {
    expect(resolveLevel({ manual: null, zoom: 10, levels: ["district"] })).toBe("district");
    expect(resolveLevel({ manual: null, zoom: 4, levels: ["district", "upazila"] })).toBe("district");
  });

  it("keeps a manual choice, even one without data", () => {
    expect(resolveLevel({ manual: "upazila", zoom: 4, levels: ["district"] })).toBe("upazila");
  });
});
