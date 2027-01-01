import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { PrintButton } from "@/components/ui/PrintButton";
import { DataNatureBadge, DemoBadge } from "@/components/ui/Badges";
import { CoefficientNote, CorrelatedErrorsNote, DeltaText } from "@/features/scenarios/RunNotes";
import { getSimulationRun } from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "Policy scenario brief (PDF)" };
export const dynamic = "force-dynamic";

export default async function ScenarioBriefReportPage({
  params,
}: {
  params: Promise<{ runId: string }>;
}) {
  const { runId } = await params;
  const parsedId = Number(runId);
  if (!Number.isInteger(parsedId) || parsedId <= 0) notFound();

  const res = await getSimulationRun(parsedId);
  if (!res.ok) notFound();
  const run = res.data.data;

  return (
    <article
      data-testid="scenario-policy-brief"
      className="mx-auto max-w-4xl space-y-6 rounded-lg border border-slate-200 bg-white p-6 shadow-sm print:border-0 print:p-0 print:shadow-none"
    >
      <div className="no-print flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-4">
        <Link href="/scenarios" className="text-xs font-semibold text-brand-700 underline">
          ← Back to Scenario Lab
        </Link>
        <div className="flex items-center gap-2">
          <a
            href={`/api/v1/scenarios/runs/${run.id}/brief`}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
          >
            Download Markdown (.md)
          </a>
          <PrintButton label="Print / Save as PDF" />
        </div>
      </div>

      <header className="border-b border-slate-200 pb-4">
        <div className="flex flex-wrap items-center gap-2">
          <DataNatureBadge nature="scenario" />
          {run.is_demo && <DemoBadge />}
          <span className="font-mono text-xs text-slate-600">
            Run #{run.id} · {run.scenario_slug}
          </span>
        </div>
        <h1 className="mt-2 text-2xl font-bold text-slate-900">{run.scenario_name}</h1>
        <p className="mt-1 text-sm text-slate-700">
          Bangladesh Agricultural Digital Twin — Reproducible Policy Scenario Brief
        </p>
        <div className="mt-3 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
          <strong>HYPOTHETICAL SCENARIO — NON-CAUSAL (supports_causal_claims = false):</strong>{" "}
          This brief summarizes deterministic sensitivity outputs from explicit user assumptions. It
          is not scientifically peer-reviewed (SCI-08), legally approved (GOV-01), or
          government-certified.
        </div>
      </header>

      <section className="grid gap-3 text-xs sm:grid-cols-2">
        <div className="rounded bg-slate-50 p-3">
          <p className="font-semibold text-slate-900">Scope &amp; Horizon</p>
          <p className="mt-1">
            Geography: <strong>{run.scope_name_en}</strong> ({run.scope_code})
          </p>
          <p>
            Crop: <strong>{run.crop_name_en}</strong> ({run.crop_code})
          </p>
          <p>
            Target horizon: <strong>{run.target_period_label}</strong> ({run.horizon_type})
          </p>
        </div>
        <div className="rounded bg-slate-50 p-3 font-mono text-[11px]">
          <p className="font-sans text-xs font-semibold text-slate-900">
            Reproducibility (REPRO-02)
          </p>
          <p className="mt-1">model: {run.model_version_slug}</p>
          <p>
            code: {run.code_version} · seed: {run.seed} · {run.execution_ms ?? 0} ms
          </p>
          <p>
            actor: {run.requested_by} ({run.requested_role})
          </p>
        </div>
      </section>

      <section>
        <h2 className="text-base font-semibold text-slate-900">
          Baseline vs. Scenario Comparison (with 80% &amp; 95% Uncertainty Intervals)
        </h2>
        <div className="mt-2 overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead>
              <tr className="bg-slate-50 text-left font-semibold text-slate-700">
                <th className="px-2.5 py-2">Metric</th>
                <th className="px-2.5 py-2">Unit</th>
                <th className="px-2.5 py-2 text-right">Baseline</th>
                <th className="px-2.5 py-2 text-right">Scenario</th>
                <th className="px-2.5 py-2 text-right">Delta %</th>
                <th className="px-2.5 py-2 text-right">80% Interval</th>
                <th className="px-2.5 py-2 text-right">95% Interval</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {run.outputs.map((o) => (
                <tr key={o.metric_code}>
                  <td className="px-2.5 py-1.5 font-medium text-slate-900">{o.metric_label}</td>
                  <td className="px-2.5 py-1.5 font-mono text-slate-600">{o.unit}</td>
                  <td className="px-2.5 py-1.5 text-right font-mono">
                    {o.baseline_value?.toLocaleString(undefined, { maximumFractionDigits: 2 }) ??
                      "—"}
                  </td>
                  <td className="px-2.5 py-1.5 text-right font-mono font-semibold">
                    {o.scenario_value?.toLocaleString(undefined, { maximumFractionDigits: 2 }) ??
                      "—"}
                  </td>
                  <td className="px-2.5 py-1.5 text-right font-mono">
                    <DeltaText delta={o} />
                  </td>
                  <td className="px-2.5 py-1.5 text-right font-mono text-[11px]">
                    {o.lower_80 != null && o.upper_80 != null
                      ? `[${o.lower_80.toLocaleString(undefined, { maximumFractionDigits: 2 })}, ${o.upper_80.toLocaleString(undefined, { maximumFractionDigits: 2 })}]`
                      : "—"}
                  </td>
                  <td className="px-2.5 py-1.5 text-right font-mono text-[11px]">
                    {o.lower_95 != null && o.upper_95 != null
                      ? `[${o.lower_95.toLocaleString(undefined, { maximumFractionDigits: 2 })}, ${o.upper_95.toLocaleString(undefined, { maximumFractionDigits: 2 })}]`
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {run.run_kind === "batch" && (
        <section className="space-y-2">
          <p className="text-sm text-slate-700">
            {run.districts_done} of {run.districts_total} districts finished, {run.districts_failed} failed.
          </p>
          {run.national_null_reason ? (
            <p className="text-sm text-slate-700">{run.national_null_reason}</p>
          ) : (
            <CorrelatedErrorsNote />
          )}
          <CoefficientNote />
        </section>
      )}

      <section className="grid gap-4 text-xs md:grid-cols-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Explicit Assumptions</h2>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-slate-700">
            {run.assumptions.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Scientific Limitations</h2>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-slate-700">
            {run.limitations.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </div>
      </section>

      <section className="border-t border-slate-200 pt-4 text-xs">
        <h2 className="text-sm font-semibold text-slate-900">Input Dataset Checksums (SHA-256)</h2>
        <ul className="mt-1.5 space-y-1 font-mono text-[11px] text-slate-700">
          {Object.entries(run.dataset_checksums).map(([slug, sha]) => (
            <li key={slug}>
              <strong>{slug}:</strong> {sha}
            </li>
          ))}
        </ul>
      </section>
    </article>
  );
}
