import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { LayerPanel } from "@/features/map/LayerPanel";
import type { SpatialLayer } from "@/lib/api/schemas";

const admin: SpatialLayer = {
  slug: "admin-boundaries",
  name: "Administrative boundaries",
  description: "Division, district and upazila boundaries.",
  kind: "vector",
  category: "administrative",
  available: true,
  availability: "served",
  visibility_default: true,
  opacity_default: 1,
  legend: [{ label: "District", color: "#4b5563" }],
  intended_use: "Navigation",
  limitations: "Not a legal survey.",
  attribution: "COD-AB",
  planned_source: null,
  access_classification: "open",
  dataset_slug: "cod-ab-bgd",
  is_demo: false,
  publication: {
    version: "cod-ab-bgd-v03",
    audience: "internal",
    status: "active",
    boundary_version: "cod-ab-bgd-v03",
    tile_template: "/spatial/tiles/admin-boundaries/cod-ab-bgd-v03/{z}/{x}/{y}",
  },
  min_zoom: 0,
  max_zoom: 14,
  supports_3d: true,
  sort_order: 90,
  temporal_type: "static",
  reference_date: null,
  observation_start: null,
  observation_end: null,
  update_frequency: "static",
  available_timestamps: null,
};

const rivers: SpatialLayer = {
  ...admin,
  slug: "rivers",
  name: "Rivers (HydroRIVERS)",
  available: false,
  availability: "unpublished",
  publication: null,
  planned_source: "WWF HydroSHEDS HydroRIVERS v1.0",
  attribution: null,
};

const landCover: SpatialLayer = {
  ...admin,
  slug: "land-cover",
  name: "Land cover (ESA WorldCover 2021)",
  kind: "raster",
  category: "land_cover",
  available: true,
  opacity_default: 0.7,
  temporal_type: "reference_year",
  reference_date: "2021-12-31",
  observation_start: "2021-01-01",
  observation_end: "2021-12-31",
  legend: [{ value: 40, label: "Cropland", color: "#f096ff" }],
  attribution: "© ESA WorldCover project 2021",
  publication: {
    version: "v200-cod-ab-bgd-v03",
    audience: "internal",
    status: "active",
    boundary_version: null,
    tile_template: "/spatial/raster/land-cover/v200-cod-ab-bgd-v03/{z}/{x}/{y}.png",
  },
};

describe("layer panel", () => {
  it("toggles visibility and opacity for served layers", async () => {
    const user = userEvent.setup();
    const onToggle = vi.fn();
    const onOpacity = vi.fn();
    render(
      <LayerPanel
        layers={[admin, rivers, landCover]}
        visibleIds={["admin-boundaries"]}
        opacity={{ "admin-boundaries": 1, "land-cover": 0.7 }}
        onToggle={onToggle}
        onOpacity={onOpacity}
      />,
    );
    expect(screen.getByTestId("layer-panel")).toBeInTheDocument();
    expect(screen.getByText("Cropland")).toBeInTheDocument();
    expect(screen.getByText(/Reference year 2021/)).toBeInTheDocument();
    expect(screen.getByLabelText("Show Rivers (HydroRIVERS)")).toBeDisabled();
    await user.click(screen.getByLabelText("Show Land cover (ESA WorldCover 2021)"));
    expect(onToggle).toHaveBeenCalledWith("land-cover", true);
    await user.click(screen.getByLabelText("Administrative boundaries opacity"));
    expect(screen.getByTestId("layer-attribution-land-cover")).toHaveTextContent("ESA WorldCover");
  });
});
