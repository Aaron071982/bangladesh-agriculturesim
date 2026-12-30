import type { Metadata } from "next";

import { StatusBadge } from "@/components/ui/Badges";
import { Card, ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { SystemReadinessPanel } from "@/features/system/SystemReadinessPanel";
import {
  getForecastDrift,
  getReadiness,
  getSystemFreshness,
  getSystemMetrics,
  getSystemStorage,
} from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "System status" };
export const dynamic = "force-dynamic";

export default async function SystemPage() {
  const [result, metricsRes, driftRes, freshnessRes, storageRes] = await Promise.all([
    getReadiness(),
    getSystemMetrics(),
    getForecastDrift(),
    getSystemFreshness(),
    getSystemStorage(),
  ]);

  return (
    <>
      <PageHeader
        title="System status"
        description="Live readiness, observability metrics, model drift monitoring, dataset refresh SLAs, and institutional pilot gates."
      />
      {!result.ok ? (
        <ErrorNotice failure={result} what="system status" />
      ) : (
        <Card
          title="Dependencies"
          badge={
            <StatusBadge tone={result.data.data.status === "ready" ? "ok" : "error"}>
              {result.data.data.status}
            </StatusBadge>
          }
        >
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-600">
              <tr>
                <th scope="col" className="py-1 pr-3">Dependency</th>
                <th scope="col" className="py-1 pr-3">Status</th>
                <th scope="col" className="py-1 pr-3">Latency (ms)</th>
                <th scope="col" className="py-1">Detail</th>
              </tr>
            </thead>
            <tbody>
              {result.data.data.checks.map((c) => (
                <tr key={c.name} className="border-t border-slate-100">
                  <td className="py-1.5 pr-3">{c.name}</td>
                  <td className="py-1.5 pr-3">
                    <StatusBadge tone={c.status === "ok" ? "ok" : c.status === "error" ? "error" : "neutral"}>
                      {c.status}
                    </StatusBadge>
                  </td>
                  <td className="py-1.5 pr-3 tabular-nums">{c.latency_ms ?? "—"}</td>
                  <td className="py-1.5 break-all text-slate-700">{c.detail ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <SystemReadinessPanel
        metrics={metricsRes.ok ? metricsRes.data.data : null}
        drift={driftRes.ok ? driftRes.data.data : null}
        freshness={freshnessRes.ok ? freshnessRes.data.data : null}
        storage={storageRes.ok ? storageRes.data.data : null}
      />
    </>
  );
}
