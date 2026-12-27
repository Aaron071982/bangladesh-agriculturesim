import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DataNatureBadge, DataNatureLegend, DemoBadge } from "@/components/ui/Badges";
import { PlaceholderPanel } from "@/components/ui/Panel";
import { CatalogCard, GeographyCard, SystemStatusCard } from "@/features/dashboard/StatusCards";
import type { ApiFailure } from "@/lib/api/client";

const meta = { request_id: "r", api_version: "v1", generated_at: "2026-01-01T00:00:00Z" };

describe("labelling components", () => {
  it("placeholder panels are labelled and carry no figures", () => {
    render(
      <PlaceholderPanel title="Crop production" plannedPhase="Phase 2" description="d" requires={["Verified data"]} />,
    );
    expect(screen.getByText("Placeholder")).toBeInTheDocument();
    expect(screen.getByText("No data is displayed in this panel.")).toBeInTheDocument();
    expect(screen.getByTestId("placeholder-panel").textContent).not.toMatch(/\d{2,}/);
  });

  it("renders every data nature distinctly", () => {
    const { container } = render(<DataNatureLegend />);
    for (const label of ["Observed", "Estimated", "Forecast", "Scenario", "Reference", "Demo · synthetic"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    expect(container.querySelectorAll("dt")).toHaveLength(6);
  });

  it("badges explain themselves via title", () => {
    render(
      <>
        <DataNatureBadge nature="forecast" />
        <DemoBadge />
      </>,
    );
    expect(screen.getByText("Forecast")).toHaveAttribute("title", expect.stringContaining("uncertainty"));
    expect(screen.getByText("Demo · synthetic")).toHaveAttribute("title", expect.stringContaining("Not real"));
  });
});

const notFound: ApiFailure = {
  ok: false,
  kind: "http",
  status: 404,
  code: "not_found",
  message: "No default boundary version is loaded.",
  requestId: "r",
};

describe("dashboard status cards", () => {
  it("geography card explains missing boundaries instead of showing zeros", () => {
    render(<GeographyCard result={notFound} />);
    expect(screen.getByText(/No administrative boundaries are loaded/)).toBeInTheDocument();
    expect(screen.queryByText("0")).not.toBeInTheDocument();
  });

  it("geography card flags demo boundaries", () => {
    render(
      <GeographyCard
        result={{
          ok: true,
          data: {
            data: {
              boundary_version: {
                code: "demo-grid-v1",
                name: "DEMO grid",
                description: null,
                dataset_slug: "demo-admin-boundaries",
                valid_from: null,
                valid_to: null,
                is_default: true,
                is_demo: true,
              },
              counts: [
                { level: "division", count: 2 },
                { level: "district", count: 4 },
                { level: "upazila", count: 8 },
              ],
            },
          },
        }}
      />,
    );
    expect(screen.getByText("Demo · synthetic")).toBeInTheDocument();
    expect(screen.getByText(/synthetic DEMO units/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "demo-admin-boundaries" })).toHaveAttribute(
      "href",
      "/datasets/demo-admin-boundaries",
    );
  });

  it("system card shows API failure as an alert", () => {
    render(
      <SystemStatusCard
        result={{ ok: false, kind: "unreachable", status: null, code: "api_unreachable", message: "down", requestId: null }}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Could not load platform status");
    expect(screen.getByText("API unreachable")).toBeInTheDocument();
  });

  it("catalog card summarises ingestion status", () => {
    render(
      <CatalogCard
        result={{
          ok: true,
          data: {
            meta: { ...meta, total: 1, limit: 500, offset: 0 },
            data: [
              {
                slug: "s",
                title: "T",
                version: null,
                data_nature: "reference",
                is_demo: true,
                source: { slug: "x", name: "X", publisher: "P", homepage_url: null, description: null, is_demo: true },
                license_status: "unverified",
                ingestion_status: "ingested",
              },
            ],
          },
        }}
      />,
    );
    expect(screen.getByText("ingested: 1")).toBeInTheDocument();
    expect(screen.getByText(/1 synthetic DEMO/)).toBeInTheDocument();
  });
});
