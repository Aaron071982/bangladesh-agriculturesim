import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";

import { DataNatureBadge, DemoBadge, StatusBadge } from "@/components/ui/Badges";
import { Card, ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { getDataset } from "@/lib/api/endpoints";

export const dynamic = "force-dynamic";

type Params = Promise<{ slug: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  return { title: `Dataset ${(await params).slug}` };
}

const NOT_RECORDED = <span className="italic text-slate-500">Not recorded</span>;

function Field({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="grid grid-cols-3 gap-2 border-b border-slate-100 py-1.5 text-sm">
      <dt className="text-slate-600">{label}</dt>
      <dd className="col-span-2 break-words">{value ?? NOT_RECORDED}</dd>
    </div>
  );
}

const fmt = (iso: string | null) => (iso ? new Date(iso).toISOString().replace(".000Z", "Z") : null);

export default async function DatasetPage({ params }: { params: Params }) {
  const { slug } = await params;
  const result = await getDataset(slug);
  if (!result.ok) {
    if (result.status === 404) notFound();
    return <ErrorNotice failure={result} what={`dataset ${slug}`} />;
  }
  const d = result.data.data;
  return (
    <>
      <PageHeader title={d.title} description={d.description ?? undefined} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <DataNatureBadge nature={d.data_nature} />
        {d.is_demo && <DemoBadge />}
        <StatusBadge tone={d.license.status === "verified" ? "ok" : "warn"}>
          {`licence ${d.license.status}`}
        </StatusBadge>
        <StatusBadge tone={d.ingestion.status === "ingested" ? "ok" : "neutral"}>
          {d.ingestion.status}
        </StatusBadge>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Source & licence">
          <dl>
            <Field label="Publisher" value={d.source.publisher} />
            <Field label="Source" value={d.source.name} />
            <Field
              label="Source URL"
              value={d.source_url ? <a className="underline" href={d.source_url} rel="noreferrer noopener">{d.source_url}</a> : null}
            />
            <Field label="Accessed" value={fmt(d.accessed_at)} />
            <Field label="Licence" value={d.license.name} />
            <Field label="Licence status" value={d.license.status} />
            <Field label="Verified by" value={d.license.verified_by} />
            <Field label="Verified at" value={fmt(d.license.verified_at)} />
            <Field label="Citation" value={d.citation} />
          </dl>
        </Card>
        <Card title="Coverage">
          <dl>
            <Field label="Geographic coverage" value={d.geographic_coverage.description} />
            <Field label="Spatial resolution" value={d.geographic_coverage.spatial_resolution} />
            <Field label="Admin level" value={d.geographic_coverage.admin_level} />
            <Field label="Temporal start" value={d.temporal_coverage.start} />
            <Field label="Temporal end" value={d.temporal_coverage.end} />
            <Field label="Temporal resolution" value={d.temporal_coverage.resolution} />
            <Field label="Refresh cadence" value={d.temporal_coverage.refresh_cadence} />
          </dl>
        </Card>
        <Card title="Variables and units">
          {d.variables.length === 0 ? (
            <p className="text-sm text-slate-700">No variables documented.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-600">
                <tr>
                  <th scope="col" className="py-1 pr-3">Code</th>
                  <th scope="col" className="py-1 pr-3">Name</th>
                  <th scope="col" className="py-1 pr-3">Unit</th>
                  <th scope="col" className="py-1">Type</th>
                </tr>
              </thead>
              <tbody>
                {d.variables.map((v) => (
                  <tr key={v.code} className="border-t border-slate-100">
                    <td className="py-1 pr-3 font-mono text-xs">{v.code}</td>
                    <td className="py-1 pr-3">{v.name}</td>
                    <td className="py-1 pr-3 font-mono text-xs">{v.unit}</td>
                    <td className="py-1">{v.value_type}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
        <Card title="Ingestion">
          <dl>
            <Field label="Status" value={d.ingestion.status} />
            <Field label="Message" value={d.ingestion.message} />
            <Field label="Last ingested" value={fmt(d.ingestion.last_ingested_at)} />
            <Field label="Format" value={d.ingestion.file_format} />
            <Field label="Method" value={d.ingestion.download_method} />
            <Field
              label="SHA-256"
              value={d.ingestion.checksum_sha256 ? <code className="text-xs">{d.ingestion.checksum_sha256}</code> : null}
            />
            <Field label="Quality notes" value={d.quality_notes} />
          </dl>
          <h3 className="mb-1 mt-4 text-sm font-semibold">Recent runs</h3>
          <ul className="space-y-1 text-sm">
            {d.recent_ingestion_runs.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-2">
                <StatusBadge tone={r.status === "succeeded" ? "ok" : r.status === "failed" ? "error" : "neutral"}>
                  {r.status}
                </StatusBadge>
                <span className="text-slate-700">{fmt(r.started_at)}</span>
                {r.records_loaded !== null && <span className="text-slate-600">{r.records_loaded} records</span>}
                {r.code_version && <span className="text-slate-600">code v{r.code_version}</span>}
              </li>
            ))}
            {d.recent_ingestion_runs.length === 0 && <li className="text-slate-600">No runs recorded.</li>}
          </ul>
        </Card>
      </div>
      <p className="mt-6 text-sm">
        <Link className="underline" href="/datasets">
          ← Back to catalog
        </Link>
      </p>
    </>
  );
}
