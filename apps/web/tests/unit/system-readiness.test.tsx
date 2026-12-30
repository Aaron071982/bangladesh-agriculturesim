import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SystemReadinessPanel } from "@/features/system/SystemReadinessPanel";

describe("SystemReadinessPanel (Phase 7)", () => {
  it("renders observability metrics, drift monitor, freshness SLAs, storage, and honest governance gates", () => {
    render(
      <SystemReadinessPanel
        metrics={{
          service: "bdtwin-api",
          version: "0.1.0",
          environment: "development",
          uptime_seconds: 120.5,
          requests_total: 42,
          in_flight_requests: 1,
          errors_4xx_total: 2,
          errors_5xx_total: 0,
          error_rate_pct: 0,
          latency_p50_ms: 8.4,
          latency_p95_ms: 21.3,
          latency_p99_ms: 35.0,
          rate_limit_enabled: false,
          rate_limit_rejected_total: 0,
          routes: [],
        }}
        drift={{
          checked_at: "2026-12-30T00:00:00Z",
          overall_status: "ok",
          models_checked: 1,
          ok_count: 1,
          warning_count: 0,
          drift_count: 0,
          insufficient_data_count: 0,
          disclaimer: "Automated statistical drift diagnostics (FCST-08).",
          models: [
            {
              model_slug: "boro-yield-ridge-v1",
              model_name: "Boro Rice Yield Ridge",
              algorithm: "ridge",
              crop_code: "boro",
              target_variable: "yield_t_ha",
              unit: "t/ha",
              status: "ok",
              evaluation_window_type: "latest_backtest_fold",
              evaluation_period: "2023-24",
              evaluated_count: 64,
              baseline_rmse: 0.2134,
              baseline_mae: 0.16,
              recent_rmse: 0.205,
              recent_mae: 0.155,
              mean_bias: 0.01,
              rmse_ratio: 0.96,
              coverage_80_pct: 81.3,
              coverage_95_pct: 95.3,
              target_psi: 0.04,
              alerts: [],
              methodology_note: "Test note",
            },
          ],
        }}
        freshness={{
          checked_at: "2026-12-30T00:00:00Z",
          total_datasets: 1,
          fresh_count: 1,
          approaching_sla_count: 0,
          stale_count: 0,
          unscheduled_count: 0,
          datasets: [
            {
              slug: "brri-bbs-rice-2012-2024",
              title: "BRRI/BBS 64-District Rice",
              publisher: "BRRI / BBS",
              ingestion_status: "ingested",
              temporal_resolution: "annual",
              refresh_cadence: "annual",
              sla_max_age_days: 420,
              last_ingested_at: "2026-12-27T00:00:00Z",
              age_days: 3,
              status: "fresh",
              is_demo: false,
            },
          ],
        }}
        storage={{
          status: "ok",
          bucket: "bdtwin-artifacts",
          object_count: 2,
          total_bytes: 4096,
          recent_objects: [
            {
              key: "models/boro-yield-ridge-v1/model_card.json",
              size_bytes: 2048,
              last_modified: "2026-12-30T00:00:00Z",
              etag: "abc",
              content_type: "application/json",
            },
          ],
          detail: "Connected",
        }}
      />,
    );

    expect(screen.getByText(/API Observability & SLO Metrics/i)).toBeInTheDocument();
    expect(screen.getByText("Boro Rice Yield Ridge")).toBeInTheDocument();
    expect(screen.getByText("BRRI/BBS 64-District Rice")).toBeInTheDocument();
    expect(screen.getByText("models/boro-yield-ridge-v1/model_card.json")).toBeInTheDocument();
    expect(screen.getByText("BLOCKED")).toBeInTheDocument();
    expect(screen.getByText("LOCALHOST ONLY")).toBeInTheDocument();
  });
});
