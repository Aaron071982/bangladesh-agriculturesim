import type { Metadata } from "next";
import Link from "next/link";

import { DataNatureBadge, DemoBadge, StatusBadge } from "@/components/ui/Badges";
import { Card, EmptyNotice, ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { listDatasets } from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "Data & provenance" };
export const dynamic = "force-dynamic";

export default async function DatasetsPage() {
  const result = await listDatasets();
  return (
    <>
      <PageHeader
        title="Data & provenance"
        description="Every dataset the platform knows about, with publisher, licence status, data nature and ingestion state."
      />
      {!result.ok ? (
        <ErrorNotice failure={result} what="the dataset catalog" />
      ) : result.data.data.length === 0 ? (
        <EmptyNotice>No datasets are registered.</EmptyNotice>
      ) : (
        <Card title={`${result.data.meta.total} dataset${result.data.meta.total === 1 ? "" : "s"}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Dataset catalog</caption>
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-600">
                <tr>
                  <th scope="col" className="py-2 pr-4">Dataset</th>
                  <th scope="col" className="py-2 pr-4">Publisher</th>
                  <th scope="col" className="py-2 pr-4">Nature</th>
                  <th scope="col" className="py-2 pr-4">Licence</th>
                  <th scope="col" className="py-2">Ingestion</th>
                </tr>
              </thead>
              <tbody>
                {result.data.data.map((d) => (
                  <tr key={d.slug} className="border-b border-slate-100 align-top">
                    <td className="py-2 pr-4">
                      <Link className="font-medium text-brand-700 underline" href={`/datasets/${d.slug}`}>
                        {d.title}
                      </Link>
                      <div className="mt-1 flex gap-1">
                        {d.is_demo && <DemoBadge />}
                        {d.version && <span className="text-xs text-slate-600">v{d.version}</span>}
                      </div>
                    </td>
                    <td className="py-2 pr-4">{d.source.publisher}</td>
                    <td className="py-2 pr-4">
                      <DataNatureBadge nature={d.data_nature} />
                    </td>
                    <td className="py-2 pr-4">
                      <StatusBadge tone={d.license_status === "verified" ? "ok" : "warn"}>
                        {d.license_status}
                      </StatusBadge>
                    </td>
                    <td className="py-2">
                      <StatusBadge
                        tone={d.ingestion_status === "ingested" ? "ok" : d.ingestion_status === "failed" ? "error" : "neutral"}
                      >
                        {d.ingestion_status}
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
