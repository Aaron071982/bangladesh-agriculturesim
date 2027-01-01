import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("echarts", () => ({
  init: () => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
  }),
}));

import { AdvancedAnalyticsWorkspace } from "@/features/analytics/AdvancedAnalyticsWorkspace";

describe("AdvancedAnalyticsWorkspace (DSS-04/06, GEO-14, SIM-08/09)", () => {
  it("switches across all 5 advanced analytics tabs and surfaces non-causal caveats", () => {
    render(
      <AdvancedAnalyticsWorkspace
        districts={[
          {
            code: "BD5064",
            name_en: "Naogaon",
            name_bn: "নওগাঁ",
            name_bn_available: true,
            level: "district",
            parent: { code: "BD50", name_en: "Rajshahi", level: "division" },
            boundary_version: "cod-ab-bgd-v03",
            has_geometry: true,
            children_count: 11,
            is_demo: false,
            entity_id: 1,
            bbox: null,
            centroid: null,
            codes: [],
            aliases: [],
          },
        ]}
        initialAlerts={{
          generated_at: "2026-12-30T00:00:00Z",
          total_alerts: 1,
          critical_count: 1,
          warning_count: 0,
          advisory_count: 0,
          by_category: { drought: 1 },
          alerts: [
            {
              alert_id: "drought-BD5064-2024-04",
              category: "drought",
              severity: "critical",
              admin_code: "BD5064",
              admin_name_en: "Naogaon",
              admin_name_bn: "নওগাঁ",
              period_label: "2024-04",
              metric_label: "SPEI-3",
              observed_value: -1.8,
              threshold_value: -1.6,
              unit: "index",
              data_nature: "estimated",
              dataset_slug: null,
              summary: "Naogaon recorded SPEI-3 of -1.80.",
            },
          ],
          unmonitored_domains: ["SRDI coastal soil salinity ECe (blocked)"],
          disclaimer: "Rule-based analytical monitoring alerts only.",
        }}
        initialExplain={{
          admin_code: "BD5064",
          admin_name_en: "Naogaon",
          admin_name_bn: "নওগাঁ",
          crop_code: "rice_boro",
          crop_name_en: "Boro rice",
          period_label: "2023-24",
          observed_yield_t_ha: 4.65,
          benchmark_yield_t_ha: 4.2,
          residual_unexplained_t_ha: 0.12,
          contributions: [
            {
              driver_code: "historical_persistence",
              driver_label: "Prior-season district productivity",
              feature_value: 4.55,
              benchmark_value: 4.2,
              unit: "t/ha",
              contribution_t_ha: 0.23,
              share_of_explained_pct: 70.0,
              direction: "positive",
              caveat: "Associative persistence.",
            },
          ],
          supports_causal_claims: false,
          caveats: ["Statistical association only; not a causal policy effect."],
        }}
        initialTimeline={{
          crop_code: "rice_boro",
          crop_name_en: "Boro rice",
          data_nature: "observed",
          notes: ["Official BRRI/BBS series."],
          years: [
            {
              period_label: "2023-24",
              national_area_ha: 4850000,
              national_production_mt: 21000000,
              national_weighted_yield_t_ha: 4.33,
              national_irrigation_mcm: 33760,
              districts_reporting: 64,
              top_districts: [
                {
                  admin_code: "BD5064",
                  admin_name_en: "Naogaon",
                  admin_name_bn: "নওগাঁ",
                  yield_t_ha: 4.65,
                  area_ha: 190000,
                  production_mt: 883500,
                  irrigation_volume_mcm: 1400,
                  min_spei3: null,
                  max_temp_c: null,
                  peak_flooded_cropland_ha: null,
                },
              ],
            },
          ],
        }}
        initialOptimize={{
          objective: "production",
          crop_code: "rice_boro",
          period_label: "2023-24",
          water_budget_pct: 95,
          min_equity_floor_pct: 80,
          max_district_cap_pct: 110,
          subsidy_budget_m_bdt: 5000,
          total_baseline_water_mm3: 33760,
          total_allocated_water_mm3: 32072,
          total_baseline_production_t: 21000000,
          total_optimized_production_t: 20750000,
          production_delta_t: -250000,
          production_delta_pct: -1.19,
          water_saved_mm3: 1688,
          shadow_price_t_per_mm3: 540,
          districts_count: 64,
          allocations: [
            {
              admin_code: "BD5064",
              admin_name_en: "Naogaon",
              admin_name_bn: "নওগাঁ",
              baseline_water_mm3: 1400,
              allocated_water_mm3: 1540,
              water_delta_pct: 10,
              baseline_production_t: 883500,
              optimized_production_t: 914422,
              production_delta_t: 30922,
              allocated_subsidy_m_bdt: 240,
              marginal_return_t_per_mm3: 536,
            },
          ],
          data_nature: "scenario",
          is_hypothetical: true,
          supports_causal_claims: false,
          assumptions: ["Exact bounded LP allocation."],
        }}
        initialSensitivity={{
          scope_code: "NATIONAL",
          scope_name_en: "National (all 64 districts)",
          crop_code: "rice_boro",
          crop_name_en: "Boro rice",
          n_samples: 80,
          seed: 20261230,
          parameters: [
            {
              parameter: "temp_delta_c",
              label: "Growing-season warming",
              unit: "degC",
              low_input: 0,
              high_input: 2.5,
              oat_low_production_delta_pct: 0,
              oat_high_production_delta_pct: -10.0,
              oat_swing_pct: 10.0,
              spearman_rank_corr: -0.78,
              variance_share_pct: 48.2,
            },
          ],
          quantiles: [
            {
              metric_code: "yield_t_ha",
              metric_label: "Boro rice yield",
              unit: "t/ha",
              baseline: 4.35,
              p05: 3.9,
              p25: 4.1,
              p50: 4.25,
              p75: 4.35,
              p95: 4.45,
            },
          ],
          data_nature: "scenario",
          is_hypothetical: true,
          supports_causal_claims: false,
          methodology_note: "Deterministic LHS ensemble.",
        }}
      />,
    );

    expect(screen.getByText(/Naogaon recorded SPEI-3/i)).toBeInTheDocument();
    expect(screen.getByText(/SRDI coastal soil salinity/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Explainable Drivers/i }));
    expect(screen.getByText(/Non-Causal Caveat/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Multi-Year Timeline/i }));
    expect(screen.getByText(/Play Timeline/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /LP Resource Optimizer/i }));
    expect(screen.getByText(/Solve Optimal Allocation/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Ensemble Sensitivity/i }));
    expect(screen.getByText(/Run Ensemble Sweep/i)).toBeInTheDocument();
  });

  it("says why a sensitivity sweep gave nothing", async () => {
    const message = "The Boro rice water balance is missing for Bhola (BD1009).";
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({ error: { code: "baseline_unavailable", message, details: [], request_id: null } }),
          { status: 422, headers: { "content-type": "application/json" } },
        ),
      ),
    );
    const empty = { districts: [], initialAlerts: null, initialExplain: null, initialTimeline: null, initialOptimize: null };
    render(<AdvancedAnalyticsWorkspace {...empty} initialSensitivity={null} initialSensitivityError="First load failed." />);
    fireEvent.click(screen.getByRole("tab", { name: /Ensemble Sensitivity/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("First load failed.");
    fireEvent.click(screen.getByRole("button", { name: "Run Ensemble Sweep" }));
    expect(await screen.findByText(message)).toBeInTheDocument();
  });
});
