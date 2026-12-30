"use client";

import type { SpatialLayer } from "@/lib/api/schemas";

const PRIMARY = ["admin-boundaries", "basemap", "rivers", "land-cover"] as const;

function temporalLabel(layer: SpatialLayer): string {
  if (layer.temporal_type === "reference_year" && layer.reference_date) {
    return `Reference year ${layer.reference_date.slice(0, 4)} (not a time series)`;
  }
  if (layer.temporal_type === "static") {
    return "Static baseline (no time slider)";
  }
  return layer.update_frequency ?? layer.temporal_type;
}

function statusText(layer: SpatialLayer): string {
  if (layer.availability === "restricted") return "Restricted - agency agreement required";
  if (layer.availability === "planned") return "Planned - source not acquired";
  if (layer.availability === "unpublished") return "Not published for this deployment";
  return "Available";
}

export function LayerPanel({
  layers,
  visibleIds,
  opacity,
  onToggle,
  onOpacity,
}: {
  layers: SpatialLayer[];
  visibleIds: string[];
  opacity: Record<string, number>;
  onToggle: (slug: string, visible: boolean) => void;
  onOpacity: (slug: string, value: number) => void;
}) {
  const primary = PRIMARY.map((slug) => layers.find((l) => l.slug === slug)).filter(
    (l): l is SpatialLayer => Boolean(l),
  );
  const extra = layers.filter((l) => !PRIMARY.includes(l.slug as (typeof PRIMARY)[number]));

  return (
    <section data-testid="layer-panel" aria-labelledby="layer-panel-heading" className="space-y-3">
      <h2 id="layer-panel-heading" className="text-sm font-semibold text-slate-900">
        Map layers
      </h2>
      <ul className="space-y-3">
        {primary.map((layer) => {
          const enabled = layer.available && Boolean(layer.publication?.tile_template);
          const checked = enabled && visibleIds.includes(layer.slug);
          const value = opacity[layer.slug] ?? layer.opacity_default;
          return (
            <li key={layer.slug} className="rounded-md border border-slate-200 bg-surface p-3" data-testid={`layer-card-${layer.slug}`}>
              <div className="flex items-start justify-between gap-2">
                <label className="flex items-start gap-2 text-sm font-medium text-slate-900">
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={!enabled}
                    aria-label={`Show ${layer.name}`}
                    onChange={(event) => onToggle(layer.slug, event.target.checked)}
                  />
                  <span>{layer.name}</span>
                </label>
                <span className="text-xs text-slate-600">{statusText(layer)}</span>
              </div>
              <p className="mt-1 text-xs text-slate-600">{layer.description}</p>
              <p className="mt-1 text-xs text-slate-600">
                Source: {layer.planned_source ?? layer.dataset_slug ?? "Not recorded"}. Version:{" "}
                {layer.publication?.version ?? "unpublished"}. {temporalLabel(layer)}.
              </p>
              {layer.attribution && (
                <p className="mt-1 text-xs text-slate-700" data-testid={`layer-attribution-${layer.slug}`}>
                  {layer.attribution}
                </p>
              )}
              {layer.limitations && <p className="mt-1 text-xs text-slate-600">{layer.limitations}</p>}
              <label className="mt-2 flex items-center gap-2 text-xs text-slate-700">
                Opacity
                <input
                  type="range"
                  min={0}
                  max={100}
                  disabled={!enabled}
                  value={Math.round(value * 100)}
                  aria-label={`${layer.name} opacity`}
                  onChange={(event) => onOpacity(layer.slug, Number(event.target.value) / 100)}
                />
                <span>{Math.round(value * 100)}%</span>
              </label>
              {layer.legend && layer.legend.length > 0 && (
                <ul className="mt-2 space-y-1" aria-label={`${layer.name} legend`}>
                  {layer.legend.map((item) => {
                    const label = String(item.label ?? item.value ?? "");
                    const color = typeof item.color === "string" ? item.color : "#64748b";
                    return (
                      <li key={label} className="flex items-center gap-2 text-xs text-slate-700">
                        <span className="inline-block h-3 w-3 rounded-sm border border-slate-300" style={{ background: color }} />
                        {label}
                      </li>
                    );
                  })}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
      {extra.length > 0 && (
        <details>
          <summary className="cursor-pointer text-xs text-slate-700">Other registered layers</summary>
          <ul className="mt-2 space-y-1 text-xs text-slate-600">
            {extra.map((layer) => (
              <li key={layer.slug}>
                {layer.name}: {statusText(layer)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
