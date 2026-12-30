import { StatusBadge } from "@/components/ui/Badges";
import { Card } from "@/components/ui/Panel";
import type {
  DriftSummary,
  FreshnessReport,
  ObjectStorageStatus,
  SystemMetrics,
} from "@/lib/api/schemas";

interface Props {
  metrics: SystemMetrics | null;
  drift: DriftSummary | null;
  freshness: FreshnessReport | null;
  storage: ObjectStorageStatus | null;
}

function driftTone(status: DriftSummary["overall_status"]): "ok" | "warn" | "error" | "neutral" {
  if (status === "ok") return "ok";
  if (status === "warning") return "warn";
  if (status === "drift_detected") return "error";
  return "neutral";
}

function freshnessTone(status: string): "ok" | "warn" | "error" | "neutral" {
  if (status === "fresh") return "ok";
  if (status === "approaching_sla") return "warn";
  if (status === "stale") return "error";
  return "neutral";
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`;
}

export function SystemReadinessPanel({ metrics, drift, freshness, storage }: Props) {
  return (
    <div className="mt-6 space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <Card
          title="API Observability & SLO Metrics (PLAT-15)"
          badge={
            metrics ? (
              <StatusBadge tone={metrics.error_rate_pct > 2 ? "error" : "ok"}>
                {metrics.error_rate_pct > 2 ? "elevated_errors" : "healthy"}
              </StatusBadge>
            ) : (
              <StatusBadge tone="neutral">unavailable</StatusBadge>
            )
          }
        >
          {metrics ? (
            <div className="space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded border border-slate-200 p-2.5">
                  <div className="text-xs text-slate-500">Requests</div>
                  <div className="text-lg font-semibold tabular-nums">{metrics.requests_total}</div>
                </div>
                <div className="rounded border border-slate-200 p-2.5">
                  <div className="text-xs text-slate-500">p50 / p95 (ms)</div>
                  <div className="text-lg font-semibold tabular-nums">
                    {metrics.latency_p50_ms ?? "—"} / {metrics.latency_p95_ms ?? "—"}
                  </div>
                </div>
                <div className="rounded border border-slate-200 p-2.5">
                  <div className="text-xs text-slate-500">5xx Rate</div>
                  <div className="text-lg font-semibold tabular-nums">
                    {metrics.error_rate_pct.toFixed(2)}%
                  </div>
                </div>
                <div className="rounded border border-slate-200 p-2.5">
                  <div className="text-xs text-slate-500">Rate Limiter</div>
                  <div className="text-sm font-semibold">
                    {metrics.rate_limit_enabled ? "Active" : "Local opt-in"}
                  </div>
                  <div className="text-xs text-slate-500 tabular-nums">
                    429s: {metrics.rate_limit_rejected_total}
                  </div>
                </div>
              </div>
              <p className="text-xs text-slate-600">
                Uptime: <span className="tabular-nums">{metrics.uptime_seconds}s</span> · W3C{" "}
                <code>traceparent</code> &amp; <code>x-request-id</code> active · Prometheus scrape
                endpoint at <code>/api/v1/system/metrics/prometheus</code>.
              </p>
            </div>
          ) : (
            <p className="text-sm text-slate-600">Metrics snapshot unavailable.</p>
          )}
        </Card>

        <Card
          title="Private Object Storage Artifacts (PLAT-12)"
          badge={
            storage ? (
              <StatusBadge
                tone={
                  storage.status === "ok"
                    ? "ok"
                    : storage.status === "error"
                      ? "error"
                      : "neutral"
                }
              >
                {storage.status}
              </StatusBadge>
            ) : (
              <StatusBadge tone="neutral">unavailable</StatusBadge>
            )
          }
        >
          {storage ? (
            <div className="space-y-2 text-sm">
              <div className="flex flex-wrap gap-4 text-slate-700">
                <span>
                  Bucket: <code>{storage.bucket ?? "—"}</code>
                </span>
                <span className="tabular-nums">Objects: {storage.object_count}</span>
                <span className="tabular-nums">Total: {formatBytes(storage.total_bytes)}</span>
              </div>
              {storage.detail ? <p className="text-xs text-slate-600">{storage.detail}</p> : null}
              {storage.recent_objects.length > 0 ? (
                <ul className="divide-y divide-slate-100 rounded border border-slate-200 text-xs">
                  {storage.recent_objects.slice(0, 5).map((obj) => (
                    <li key={obj.key} className="flex items-center justify-between px-2.5 py-1.5">
                      <span className="truncate font-mono text-slate-800">{obj.key}</span>
                      <span className="ml-2 shrink-0 tabular-nums text-slate-500">
                        {formatBytes(obj.size_bytes)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-500">
                  Run <code>make storage-sync</code> to archive model cards and simulation run
                  manifests with SHA-256 verification.
                </p>
              )}
            </div>
          ) : (
            <p className="text-sm text-slate-600">Object storage status unavailable.</p>
          )}
        </Card>
      </div>

      <Card
        title="Model Drift & Calibration Monitor (FCST-08)"
        badge={
          drift ? (
            <StatusBadge tone={driftTone(drift.overall_status)}>{drift.overall_status}</StatusBadge>
          ) : (
            <StatusBadge tone="neutral">unavailable</StatusBadge>
          )
        }
      >
        {drift ? (
          <div className="space-y-3 text-sm">
            <p className="text-xs text-slate-600">{drift.disclaimer}</p>
            {drift.models.length === 0 ? (
              <p className="text-slate-600">No active forecasting models registered yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="uppercase text-slate-600">
                    <tr>
                      <th scope="col" className="py-1.5 pr-3">Model</th>
                      <th scope="col" className="py-1.5 pr-3">Status</th>
                      <th scope="col" className="py-1.5 pr-3">Window</th>
                      <th scope="col" className="py-1.5 pr-3">Baseline / Recent RMSE</th>
                      <th scope="col" className="py-1.5 pr-3">80% / 95% Cov.</th>
                      <th scope="col" className="py-1.5">Target PSI</th>
                    </tr>
                  </thead>
                  <tbody>
                    {drift.models.map((m) => (
                      <tr key={m.model_slug} className="border-t border-slate-100">
                        <td className="py-1.5 pr-3 font-medium text-slate-900">
                          <div>{m.model_name}</div>
                          <div className="font-mono text-[11px] text-slate-500">{m.model_slug}</div>
                        </td>
                        <td className="py-1.5 pr-3">
                          <StatusBadge tone={driftTone(m.status)}>{m.status}</StatusBadge>
                        </td>
                        <td className="py-1.5 pr-3 text-slate-700">
                          {m.evaluation_period ?? "—"} ({m.evaluated_count})
                        </td>
                        <td className="py-1.5 pr-3 tabular-nums">
                          {m.baseline_rmse ?? "—"} / {m.recent_rmse ?? "—"} {m.unit}
                        </td>
                        <td className="py-1.5 pr-3 tabular-nums">
                          {m.coverage_80_pct !== null ? `${m.coverage_80_pct}%` : "—"} /{" "}
                          {m.coverage_95_pct !== null ? `${m.coverage_95_pct}%` : "—"}
                        </td>
                        <td className="py-1.5 tabular-nums">{m.target_psi ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ) : (
          <p className="text-sm text-slate-600">Model drift diagnostics unavailable.</p>
        )}
      </Card>

      <Card
        title="Dataset Refresh SLA & Freshness (PLAT-17)"
        badge={
          freshness ? (
            <StatusBadge tone={freshness.stale_count > 0 ? "warn" : "ok"}>
              {freshness.stale_count > 0 ? `${freshness.stale_count} stale` : "within_sla"}
            </StatusBadge>
          ) : (
            <StatusBadge tone="neutral">unavailable</StatusBadge>
          )
        }
      >
        {freshness ? (
          <div className="space-y-3 text-sm">
            <div className="flex flex-wrap gap-4 text-xs text-slate-700">
              <span>Total: {freshness.total_datasets}</span>
              <span>Fresh: {freshness.fresh_count}</span>
              <span>Approaching SLA: {freshness.approaching_sla_count}</span>
              <span>Stale: {freshness.stale_count}</span>
              <span>Unscheduled/Planned: {freshness.unscheduled_count}</span>
            </div>
            {freshness.datasets.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="uppercase text-slate-600">
                    <tr>
                      <th scope="col" className="py-1.5 pr-3">Dataset</th>
                      <th scope="col" className="py-1.5 pr-3">Status</th>
                      <th scope="col" className="py-1.5 pr-3">Cadence / SLA</th>
                      <th scope="col" className="py-1.5">Age (days)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {freshness.datasets.slice(0, 15).map((ds) => (
                      <tr key={ds.slug} className="border-t border-slate-100">
                        <td className="py-1.5 pr-3">
                          <div className="font-medium text-slate-900">{ds.title}</div>
                          <div className="font-mono text-[11px] text-slate-500">{ds.slug}</div>
                        </td>
                        <td className="py-1.5 pr-3">
                          <StatusBadge tone={freshnessTone(ds.status)}>{ds.status}</StatusBadge>
                        </td>
                        <td className="py-1.5 pr-3 text-slate-700">
                          {ds.temporal_resolution ?? ds.refresh_cadence ?? "—"}
                          {ds.sla_max_age_days ? ` (≤${ds.sla_max_age_days}d)` : ""}
                        </td>
                        <td className="py-1.5 tabular-nums">{ds.age_days ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </div>
        ) : (
          <p className="text-sm text-slate-600">Dataset freshness report unavailable.</p>
        )}
      </Card>

      <Card
        title="Institutional, Legal & Scientific Gate Status"
        badge={<StatusBadge tone="warn">Localhost pilot build</StatusBadge>}
      >
        <ul className="grid gap-2 text-xs text-slate-700 sm:grid-cols-2">
          <li>
            <strong>Legal &amp; Licensing Review (GOV-01):</strong>{" "}
            <StatusBadge tone="error">BLOCKED</StatusBadge> — awaits written government legal
            opinion on open/restricted licences &amp; MinIO AGPL.
          </li>
          <li>
            <strong>Independent Scientific Peer Review (SCI-08):</strong>{" "}
            <StatusBadge tone="warn">PENDING</StatusBadge> — 0 requirements marked{" "}
            <code>SCIENTIFICALLY_VALIDATED</code> until external domain review.
          </li>
          <li>
            <strong>Independent Security Assessment (SEC-12):</strong>{" "}
            <StatusBadge tone="warn">PENDING</StatusBadge> — pre-deployment penetration test &amp;
            federated OIDC IdP decision required.
          </li>
          <li>
            <strong>Government Hosting &amp; Residency (GOV-02):</strong>{" "}
            <StatusBadge tone="neutral">LOCALHOST ONLY</StatusBadge> — bound strictly to{" "}
            <code>127.0.0.1</code> until authorized.
          </li>
        </ul>
      </Card>
    </div>
  );
}
