import Link from "next/link";

import { DemoBadge, StatusBadge } from "@/components/ui/Badges";
import { Card, EmptyNotice, ErrorNotice } from "@/components/ui/Panel";
import type { ApiResult } from "@/lib/api/client";
import type {
  AdminSummary,
  DatasetSummary,
  IngestionStatus,
  Page,
  Readiness,
} from "@/lib/api/schemas";

const LEVEL_LABELS = { division: "Divisions", district: "Districts", upazila: "Upazilas" } as const;

export function SystemStatusCard({ result }: { result: ApiResult<{ data: Readiness }> }) {
  return (
    <Card
      title="Platform status"
      badge={
        result.ok ? (
          <StatusBadge tone={result.data.data.status === "ready" ? "ok" : "error"}>
            {result.data.data.status === "ready" ? "Ready" : "Not ready"}
          </StatusBadge>
        ) : (
          <StatusBadge tone="error">API unreachable</StatusBadge>
        )
      }
    >
      {result.ok ? (
        <ul className="space-y-1 text-sm">
          {result.data.data.checks.map((c) => (
            <li key={c.name} className="flex items-center justify-between gap-2">
              <span className="capitalize text-slate-700">{c.name.replace("_", " ")}</span>
              <StatusBadge tone={c.status === "ok" ? "ok" : c.status === "error" ? "error" : "neutral"}>
                {c.status.replace("_", " ")}
              </StatusBadge>
            </li>
          ))}
        </ul>
      ) : (
        <ErrorNotice failure={result} what="platform status" />
      )}
      <Link href="/system" className="mt-3 inline-block text-sm text-brand-700 underline">
        Service details
      </Link>
    </Card>
  );
}

export function GeographyCard({ result }: { result: ApiResult<{ data: AdminSummary }> }) {
  if (!result.ok) {
    return (
      <Card title="Administrative geography">
        {result.status === 404 ? (
          <EmptyNotice>
            No administrative boundaries are loaded. A data steward must import a boundary release
            with a verified licence (see <code>docs/DATA_CATALOG.md</code>).
          </EmptyNotice>
        ) : (
          <ErrorNotice failure={result} what="administrative geography" />
        )}
      </Card>
    );
  }
  const { boundary_version: bv, counts } = result.data.data;
  return (
    <Card title="Administrative geography" badge={bv.is_demo ? <DemoBadge /> : undefined}>
      <dl className="grid grid-cols-3 gap-2 text-center">
        {counts.map((c) => (
          <div key={c.level} className="rounded-md bg-slate-50 p-2">
            <dt className="text-xs text-slate-600">{LEVEL_LABELS[c.level]}</dt>
            <dd className="text-xl font-semibold tabular-nums">{c.count}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-xs text-slate-600">
        Record counts in boundary version <strong>{bv.name}</strong> (dataset{" "}
        <Link className="underline" href={`/datasets/${bv.dataset_slug}`}>
          {bv.dataset_slug}
        </Link>
        ).
        {bv.is_demo && " These are synthetic DEMO units, not real administrative areas."}
      </p>
    </Card>
  );
}

const INGESTION_ORDER: IngestionStatus[] = [
  "ingested",
  "ingesting",
  "registered",
  "planned",
  "failed",
  "deprecated",
];

export function CatalogCard({ result }: { result: ApiResult<Page<DatasetSummary>> }) {
  if (!result.ok) {
    return (
      <Card title="Dataset catalog">
        <ErrorNotice failure={result} what="the dataset catalog" />
      </Card>
    );
  }
  const items = result.data.data;
  const byStatus = new Map<IngestionStatus, number>();
  for (const d of items) byStatus.set(d.ingestion_status, (byStatus.get(d.ingestion_status) ?? 0) + 1);
  const demo = items.filter((d) => d.is_demo).length;
  return (
    <Card title="Dataset catalog">
      <p className="text-sm text-slate-700">
        <span className="text-xl font-semibold tabular-nums">{result.data.meta.total}</span> catalogued
        dataset{result.data.meta.total === 1 ? "" : "s"}
        {demo > 0 && ` (${demo} synthetic DEMO)`}
      </p>
      {items.length === 0 ? (
        <EmptyNotice>No datasets are registered yet.</EmptyNotice>
      ) : (
        <ul className="mt-2 flex flex-wrap gap-2 text-sm">
          {INGESTION_ORDER.filter((s) => byStatus.has(s)).map((s) => (
            <li key={s}>
              <StatusBadge tone={s === "ingested" ? "ok" : s === "failed" ? "error" : "neutral"}>
                {`${s}: ${byStatus.get(s)}`}
              </StatusBadge>
            </li>
          ))}
        </ul>
      )}
      <Link href="/datasets" className="mt-3 inline-block text-sm text-brand-700 underline">
        Browse catalog and provenance
      </Link>
    </Card>
  );
}
