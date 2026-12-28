import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SideNav } from "@/components/layout/SideNav";
import { MAP_ENGINES } from "@/features/map/engines";
import { MapViewport } from "@/features/map/MapViewport";
import { BANGLADESH_VIEW } from "@/features/map/types";
import { NAV_ITEMS, isActive } from "@/lib/navigation";

vi.mock("next/navigation", () => ({ usePathname: () => "/datasets/demo-admin-boundaries" }));

describe("navigation", () => {
  it("matches nested routes but not the root for every path", () => {
    expect(isActive("/datasets/x", "/datasets")).toBe(true);
    expect(isActive("/datasets", "/")).toBe(false);
    expect(isActive("/", "/")).toBe(true);
    expect(isActive("/datasetsx", "/datasets")).toBe(false);
  });

  it("marks the current section and labels planned sections", () => {
    render(<SideNav />);
    const current = screen.getByRole("link", { current: "page" });
    expect(current).toHaveTextContent("Data & provenance");
    const planned = NAV_ITEMS.filter((i) => i.status === "placeholder").length;
    expect(screen.queryAllByText("Planned")).toHaveLength(planned);
  });

  it("mobile menu toggle exposes expanded state", async () => {
    render(<SideNav />);
    const button = screen.getByRole("button", { name: "Menu" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(button);
    expect(screen.getByRole("button", { name: "Close menu" })).toHaveAttribute("aria-expanded", "true");
  });
});

describe("map viewport", () => {
  it("lazily loads the placeholder engine when requested", async () => {
    render(<MapViewport engine="placeholder" viewState={BANGLADESH_VIEW} layers={[]} />);
    expect(await screen.findByTestId("map-placeholder")).toHaveTextContent("No geography is drawn");
  });

  it("CesiumJS is installed and available", () => {
    expect(MAP_ENGINES.maplibre.available).toBe(true);
    expect(MAP_ENGINES.cesium.available).toBe(true);
    expect(MAP_ENGINES.placeholder.available).toBe(true);
  });
});
