"use client";

/** Follows the pointer. The same facts are in the district list and the legend as text. */
export function MapTooltip({
  point,
  name,
  code,
  value,
  detail,
}: {
  point: { x: number; y: number };
  name: string;
  code: string;
  /** Formatted value with its unit, or "No verified data". */
  value?: string;
  /** Metric and period. */
  detail?: string;
}) {
  return (
    <div
      aria-hidden
      data-testid="map-tooltip"
      className="pointer-events-none absolute left-0 top-0 z-10 max-w-60 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700 shadow-md"
      style={{
        // Open away from the nearer side edge, above the pointer unless it is near the top.
        transform: `translate(${point.x}px, ${point.y}px) translate(${point.x > 260 ? "calc(-100% - 12px)" : "12px"}, ${point.y > 90 ? "calc(-100% - 8px)" : "12px"})`,
      }}
    >
      <p className="font-semibold text-slate-900">
        {name} <span className="font-normal text-slate-600">{code}</span>
      </p>
      {value && <p className="text-sm font-semibold tabular-nums text-slate-900">{value}</p>}
      {detail && <p>{detail}</p>}
    </div>
  );
}
