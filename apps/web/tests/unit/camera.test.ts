import { describe, expect, it } from "vitest";

import {
  cameraHeightToZoom,
  cesiumPitchToMaplibreDegrees,
  maplibrePitchToCesiumDegrees,
  zoomToCameraHeight,
} from "@/features/map/camera";
import { parseMapSearchParams, serializeMapSearchParams } from "@/features/map/map-state";
import { BANGLADESH_VIEW } from "@/features/map/types";

describe("camera conversion", () => {
  it("round-trips zoom and height approximately at Dhaka latitude", () => {
    const height = zoomToCameraHeight(8, 23.8);
    expect(height).toBeGreaterThan(10_000);
    expect(Math.abs(cameraHeightToZoom(height, 23.8) - 8)).toBeLessThan(1e-9);
  });

  it("maps MapLibre nadir pitch to Cesium -90 degrees", () => {
    expect(maplibrePitchToCesiumDegrees(0)).toBe(-90);
    expect(cesiumPitchToMaplibreDegrees(-90)).toBe(0);
  });
});

describe("3D URL state", () => {
  it("defaults to 2D and omits mode from the URL", () => {
    const state = parseMapSearchParams(new URLSearchParams());
    expect(state.viewMode).toBe("2d");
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
    expect(params.get("mode")).toBeNull();
  });

  it("preserves district, boundary version, layers and 3D mode together", () => {
    const state = parseMapSearchParams(
      new URLSearchParams("unit=BD2003&mode=3d&bv=cod-ab-bgd-v03&layers=admin-boundaries,land-cover&pitch=35"),
    );
    expect(state.selectedCode).toBe("BD2003");
    expect(state.viewMode).toBe("3d");
    expect(state.boundaryVersion).toBe("cod-ab-bgd-v03");
    expect(state.visibleLayers).toEqual(["admin-boundaries", "land-cover"]);
    expect(state.pitch).toBe(35);
    const roundTrip = parseMapSearchParams(serializeMapSearchParams(state));
    expect(roundTrip.selectedCode).toBe("BD2003");
    expect(roundTrip.viewMode).toBe("3d");
  });
});
