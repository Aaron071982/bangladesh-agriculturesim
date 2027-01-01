import { describe, expect, it } from "vitest";

import { parseMapSearchParams, serializeMapSearchParams, viewStateFromUrl } from "@/features/map/map-state";
import { BANGLADESH_VIEW } from "@/features/map/types";

describe("map URL state", () => {
  it("defaults to the national Bangladesh view", () => {
    const state = parseMapSearchParams(new URLSearchParams());
    expect(state.selectedCode).toBeNull();
    expect(state.center).toEqual(BANGLADESH_VIEW.center);
    expect(state.zoom).toBe(BANGLADESH_VIEW.zoom);
    expect(state.visibleLayers).toEqual(["admin-boundaries"]);
  });

  it("accepts a deep-linkable unit, view and boundary version", () => {
    const state = parseMapSearchParams(
      new URLSearchParams("unit=DEMO-A1&lng=89.5&lat=23.5&z=8.25&bv=demo-grid-v1&layers=admin-boundaries"),
    );
    expect(state.selectedCode).toBe("DEMO-A1");
    expect(state.center).toEqual([89.5, 23.5]);
    expect(state.zoom).toBe(8.25);
    expect(state.boundaryVersion).toBe("demo-grid-v1");
    expect(viewStateFromUrl(state).pitch).toBe(0);
  });

  it("rejects unsafe identifiers", () => {
    const state = parseMapSearchParams(new URLSearchParams("unit=../etc/passwd&bv=bad version"));
    expect(state.selectedCode).toBeNull();
    expect(state.boundaryVersion).toBeNull();
  });

  it("treats country ISO3 BGD as national context, not a selected admin unit", () => {
    const state = parseMapSearchParams(new URLSearchParams("unit=BGD&z=6"));
    expect(state.selectedCode).toBeNull();
    expect(state.zoom).toBe(6);
  });

  it("accepts case-insensitive BGD as country context", () => {
    expect(parseMapSearchParams(new URLSearchParams("unit=bgd")).selectedCode).toBeNull();
  });

  it("omits default view parameters from the URL", () => {
    const params = serializeMapSearchParams({
      selectedCode: null,
      center: BANGLADESH_VIEW.center,
      zoom: BANGLADESH_VIEW.zoom,
      bearing: 0,
      pitch: 0,
      viewMode: "2d",
      boundaryVersion: null,
      visibleLayers: ["admin-boundaries"],
    });
    expect(params.toString()).toBe("");
  });

  it("round-trips a selected district", () => {
    const params = serializeMapSearchParams({
      selectedCode: "30",
      center: [90.4, 23.7],
      zoom: 8,
      bearing: 0,
      pitch: 0,
      viewMode: "2d",
      boundaryVersion: "cod-ab-bgd-v03",
      visibleLayers: ["admin-boundaries"],
    });
    expect(parseMapSearchParams(params).selectedCode).toBe("30");
    expect(parseMapSearchParams(params).boundaryVersion).toBe("cod-ab-bgd-v03");
  });

  it("round-trips the colouring, level and pinned units", () => {
    const query = "metric=spei3&period=2025-12&level=district&cls=equal&pin=BD5064%2CBD2003";
    const state = parseMapSearchParams(new URLSearchParams(query));
    expect(state).toMatchObject({
      metric: "spei3",
      period: "2025-12",
      level: "district",
      classMethod: "equal",
      pins: ["BD5064", "BD2003"],
    });
    expect(serializeMapSearchParams(state).toString()).toBe(query);
  });

  it("keeps an unknown metric or period to be named, and drops other unusable parameters", () => {
    const state = parseMapSearchParams(
      new URLSearchParams("metric=../x&period=<b>&level=country&cls=jenks&pin=A,A,b%20d,B,C,D"),
    );
    expect(state).toMatchObject({ metric: "../x", period: "<b>", level: null, classMethod: "quantile" });
    expect(state.pins).toEqual(["A", "B", "C"]);
  });
});
