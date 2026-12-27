import type { ReactNode } from "react";

export type MetricDomain = "crop" | "climate" | "economic" | "policy" | "geographic";
export type MetricAvailability = "available" | "unavailable" | "unpublished";

const DOMAIN_LABEL: Record<MetricDomain, string> = {
  crop: "crop",
  climate: "climate",
  economic: "economic",
  policy: "policy",
  geographic: "geographic",
};

/**
 * Reserved slot for future verified metrics. Never invents agricultural, climate,
 * economic or policy statistics.
 */
export function MetricSlot({
  title,
  domain,
  status,
  children,
}: {
  title: string;
  domain: MetricDomain;
  status: MetricAvailability;
  children?: ReactNode;
}) {
  return (
    <div data-testid={`metric-slot-${domain}`} className="rounded-md border border-slate-200 bg-slate-50 p-3">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      {status === "available" ? (
        children
      ) : (
        <p className="mt-1 text-sm text-slate-700">
          Verified {DOMAIN_LABEL[domain]} metrics are not available for this unit.
          {status === "unpublished" ? " A steward has not published this layer for this deployment." : ""}
        </p>
      )}
    </div>
  );
}
