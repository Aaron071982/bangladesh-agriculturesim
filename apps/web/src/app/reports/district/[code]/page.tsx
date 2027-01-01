import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DataNatureBadge, DemoBadge, StatusBadge } from "@/components/ui/Badges";
import { ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { ReportActions } from "@/features/reports/ReportActions";
import { getDistrictReport } from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "District agricultural profile" };
export const dynamic = "force-dynamic";

function fmt(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined) return "NULL";
  return v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export default async function DistrictReportPage({
  params,
  searchParams,
}: {
  params: Promise<{ code: string }>;
  searchParams: Promise<{ bv?: string | string[] }>;
}) {
  const { code } = await params;
  const { bv } = await searchParams;
  const res = await getDistrictReport(code, typeof bv === "string" ? bv : undefined);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return <ErrorNotice failure={res} what={`district report for ${code}`} />;
  }

  const r = res.data.data;
  const forwardYield = r.forecasts.filter((f) => !f.is_backtest && f.variable_code === "yield_t_ha");

  return (
    <article className="mx-auto max-w-4xl space-y-6" data-testid="district-report">
      <PageHeader
        title={`District Profile: ${r.admin_name_en}${r.admin_name_bn ? ` (${r.admin_name_bn})` : ""}`}
        description={`P-Code ${r.admin_code} · Division: ${r.division_name_en ?? "Unknown"} · Boundary release: ${r.boundary_version} · Generated ${r.generated_at.slice(0, 19).replace("T", " ")} UTC`}
        actions={<ReportActions code={r.admin_code} boundaryVersion={r.boundary_version} />}
      />

      <section className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
        <div className="mb-1 flex items-center gap-2">
          <StatusBadge tone="warn">Internal Analytical Brief</StatusBadge>
          {r.is_demo && <DemoBadge />}
          {r.is_pilot_district && <StatusBadge tone="ok">CROP-02 Pilot District</StatusBadge>}
        </div>
        {r.pilot_agro_regime && (
          <p className="mt-1 font-medium">Agro-ecological regime: {r.pilot_agro_regime}</p>
        )}
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {r.disclaimers.map((d) => (
            <li key={d}>{d}</li>
          ))}
        </ul>
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">
            Latest Rice Statistics ({r.latest_crop_year ?? "n/a"})
          </h2>
          <DataNatureBadge nature="observed" />
        </div>
        <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
          <thead className="bg-slate-50">
            <tr>
              <th className="px-3 py-2 font-semibold">Season</th>
              <th className="px-3 py-2 text-right font-semibold">Area (ha)</th>
              <th className="px-3 py-2 text-right font-semibold">Yield (t/ha)</th>
              <th className="px-3 py-2 text-right font-semibold">Production (t, milled)</th>
              <th className="px-3 py-2 font-semibold">Quality</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 font-mono">
            {r.crop_latest.map((c) => (
              <tr key={c.crop_code}>
                <td className="px-3 py-1.5 font-sans font-medium">
                  {c.crop_name_en} {c.crop_name_bn ? `(${c.crop_name_bn})` : ""}
                </td>
                <td className="px-3 py-1.5 text-right">{fmt(c.area_ha, 0)}</td>
                <td className="px-3 py-1.5 text-right">{fmt(c.yield_t_ha, 3)}</td>
                <td className="px-3 py-1.5 text-right">{fmt(c.production_mt, 0)}</td>
                <td className="px-3 py-1.5">{c.quality_flag}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {r.climate_summary && (
        <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">
              Agroclimatic Summary ({r.climate_summary.period_start} to {r.climate_summary.period_end})
            </h2>
            <DataNatureBadge nature="estimated" />
          </div>
          <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded bg-slate-50 p-3">
              <dt className="text-xs text-slate-600">Mean annual rainfall</dt>
              <dd className="mt-1 font-mono font-semibold">
                {fmt(r.climate_summary.mean_annual_precip_mm, 1)} mm/yr
              </dd>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <dt className="text-xs text-slate-600">Mean 2 m air temp</dt>
              <dd className="mt-1 font-mono font-semibold">{fmt(r.climate_summary.mean_temp_c, 2)} °C</dd>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <dt className="text-xs text-slate-600">Peak monthly max temp</dt>
              <dd className="mt-1 font-mono font-semibold">{fmt(r.climate_summary.max_temp_c, 2)} °C</dd>
            </div>
            <div className="rounded bg-slate-50 p-3">
              <dt className="text-xs text-slate-600">Root-zone soil wetness</dt>
              <dd className="mt-1 font-mono font-semibold">
                {fmt(r.climate_summary.mean_soil_wetness, 3)} (0-1)
              </dd>
            </div>
          </dl>
        </section>
      )}

      {forwardYield.length > 0 && (
        <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">
              Boro Yield Near-Term Forecasts (2024-25 to 2026-27)
            </h2>
            <DataNatureBadge nature="forecast" />
          </div>
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50">
              <tr>
                <th className="px-3 py-2 font-semibold">Model</th>
                <th className="px-3 py-2 font-semibold">Period</th>
                <th className="px-3 py-2 text-right font-semibold">Point (t/ha)</th>
                <th className="px-3 py-2 text-right font-semibold">80% Interval (t/ha)</th>
                <th className="px-3 py-2 text-right font-semibold">95% Interval (t/ha)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-mono">
              {forwardYield.map((f) => (
                <tr key={`${f.model_slug}-${f.period_label}`}>
                  <td className="px-3 py-1.5 font-sans">{f.model_name}</td>
                  <td className="px-3 py-1.5">{f.period_label}</td>
                  <td className="px-3 py-1.5 text-right font-semibold">{f.point_estimate.toFixed(3)}</td>
                  <td className="px-3 py-1.5 text-right">
                    {f.lower_80.toFixed(3)} to {f.upper_80.toFixed(3)}
                  </td>
                  <td className="px-3 py-1.5 text-right">
                    {f.lower_95.toFixed(3)} to {f.upper_95.toFixed(3)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="mb-3 text-base font-semibold text-slate-900">
          Boro Rice 12-Year Observed Record (BRRI/BBS)
        </h2>
        <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
          <thead className="bg-slate-50">
            <tr>
              <th className="px-3 py-2 font-semibold">Crop Year</th>
              <th className="px-3 py-2 text-right font-semibold">Area (ha)</th>
              <th className="px-3 py-2 text-right font-semibold">Yield (t/ha)</th>
              <th className="px-3 py-2 text-right font-semibold">Production (t)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 font-mono">
            {r.boro_history.map((h) => (
              <tr key={h.period_label}>
                <td className="px-3 py-1.5 font-sans">{h.period_label}</td>
                <td className="px-3 py-1.5 text-right">{fmt(h.area_ha, 0)}</td>
                <td className="px-3 py-1.5 text-right">{fmt(h.yield_t_ha, 3)}</td>
                <td className="px-3 py-1.5 text-right">{fmt(h.production_mt, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="mb-3 text-base font-semibold text-slate-900">
          Citations, Licences &amp; Dataset Checksums
        </h2>
        <ul className="space-y-3 text-xs text-slate-700">
          {r.datasets.map((ds) => (
            <li key={ds.slug} className="border-b border-slate-100 pb-2 last:border-b-0">
              <div className="flex flex-wrap items-center gap-2">
                <strong className="text-slate-900">{ds.title}</strong>
                <DataNatureBadge nature={ds.data_nature} />
                <span className="font-mono text-[11px] text-slate-500">{ds.slug}</span>
              </div>
              <p className="mt-0.5">
                Publisher: {ds.publisher} · Licence: {ds.license_name ?? "Unverified"} ({ds.license_status})
              </p>
              {ds.citation && <p className="mt-0.5 italic">{ds.citation}</p>}
              {ds.checksum_sha256 && (
                <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                  SHA-256: {ds.checksum_sha256}
                </p>
              )}
            </li>
          ))}
        </ul>
      </section>
    </article>
  );
}
