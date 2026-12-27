import type { Metadata } from "next";
import Link from "next/link";

import { DemoBadge } from "@/components/ui/Badges";
import { Card, EmptyNotice, ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { getAdminUnit, listAdminUnits } from "@/lib/api/endpoints";
import type { AdminUnit } from "@/lib/api/schemas";

export const metadata: Metadata = { title: "Administrative units" };
export const dynamic = "force-dynamic";

const CODE_RE = /^[A-Za-z0-9_.-]{1,32}$/;

export default async function GeographyPage({
  searchParams,
}: {
  searchParams: Promise<{ parent?: string | string[] }>;
}) {
  const raw = (await searchParams).parent;
  const parentCode = typeof raw === "string" && CODE_RE.test(raw) ? raw : undefined;

  const [parent, units] = await Promise.all([
    parentCode ? getAdminUnit(parentCode) : Promise.resolve(null),
    parentCode ? listAdminUnits({ parentCode }) : listAdminUnits({ level: "division" }),
  ]);

  const parentUnit = parent?.ok ? parent.data.data : null;

  return (
    <>
      <PageHeader
        title="Administrative units"
        description="Browse the division → district → upazila hierarchy of the default boundary version."
      />
      <nav aria-label="Breadcrumb" className="mb-4 text-sm">
        <ol className="flex flex-wrap items-center gap-1 text-slate-700">
          <li>
            <Link className="underline" href="/geography">
              All divisions
            </Link>
          </li>
          {parentUnit?.parent && (
            <li>
              /{" "}
              <Link className="underline" href={`/geography?parent=${parentUnit.parent.code}`}>
                {parentUnit.parent.name_en}
              </Link>
            </li>
          )}
          {parentUnit && (
            <li aria-current="page">
              / <strong>{parentUnit.name_en}</strong>
            </li>
          )}
        </ol>
      </nav>

      {parent && !parent.ok && <ErrorNotice failure={parent} what={`unit ${parentCode}`} />}

      {!units.ok ? (
        units.status === 404 ? (
          <EmptyNotice>
            No administrative boundaries are loaded. Import a boundary release (see{" "}
            <code>docs/DEVELOPMENT.md</code>); for local development, run{" "}
            <code>make seed-demo</code> to load a synthetic DEMO grid.
          </EmptyNotice>
        ) : (
          <ErrorNotice failure={units} what="administrative units" />
        )
      ) : units.data.data.length === 0 ? (
        <EmptyNotice>This unit has no child units in the current boundary version.</EmptyNotice>
      ) : (
        <UnitTable units={units.data.data} total={units.data.meta.total} />
      )}
    </>
  );
}

function UnitTable({ units, total }: { units: AdminUnit[]; total: number }) {
  const anyDemo = units.some((u) => u.is_demo);
  return (
    <Card title={`${total} unit${total === 1 ? "" : "s"}`} badge={anyDemo ? <DemoBadge /> : undefined}>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Administrative units</caption>
          <thead className="border-b border-slate-200 text-xs uppercase text-slate-600">
            <tr>
              <th scope="col" className="py-2 pr-4">Name</th>
              <th scope="col" className="py-2 pr-4">Code</th>
              <th scope="col" className="py-2 pr-4">Level</th>
              <th scope="col" className="py-2 pr-4">Sub-units</th>
              <th scope="col" className="py-2 pr-4">Geometry</th>
              <th scope="col" className="py-2">Boundary version</th>
            </tr>
          </thead>
          <tbody>
            {units.map((u) => (
              <tr key={u.code} className="border-b border-slate-100">
                <td className="py-2 pr-4">
                  {u.children_count > 0 ? (
                    <Link className="font-medium text-brand-700 underline" href={`/geography?parent=${u.code}`}>
                      {u.name_en}
                    </Link>
                  ) : (
                    <span className="font-medium">{u.name_en}</span>
                  )}
                  {u.name_bn ? (
                    <span className="ml-2 text-slate-600" lang="bn">{u.name_bn}</span>
                  ) : (
                    <span className="ml-2 text-xs text-slate-500">Bangla name not supplied</span>
                  )}
                  <Link className="ml-2 text-xs text-brand-700 underline" href={`/map?unit=${u.code}`}>
                    View on map
                  </Link>
                </td>
                <td className="py-2 pr-4 font-mono text-xs">{u.code}</td>
                <td className="py-2 pr-4 capitalize">{u.level}</td>
                <td className="py-2 pr-4 tabular-nums">{u.children_count}</td>
                <td className="py-2 pr-4">{u.has_geometry ? "Yes" : "No"}</td>
                <td className="py-2 font-mono text-xs">{u.boundary_version}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
