import type { DataNature } from "@/lib/api/schemas";

const NATURE_STYLES: Record<DataNature, { label: string; className: string; help: string }> = {
  observed: {
    label: "Observed",
    className: "bg-brand-50 text-brand-900 ring-brand-600/30",
    help: "Measured or officially reported values",
  },
  estimated: {
    label: "Estimated",
    className: "bg-sky-100/80 text-sky-950 ring-sky-700/25",
    help: "Modelled estimates of past or present values",
  },
  forecast: {
    label: "Forecast",
    className: "bg-violet-100/80 text-violet-950 ring-violet-700/25",
    help: "Model projections of future values, with uncertainty",
  },
  scenario: {
    label: "Scenario",
    className: "bg-amber-100/85 text-amber-950 ring-amber-700/30",
    help: "Hypothetical outcomes under user-defined assumptions",
  },
  reference: {
    label: "Reference",
    className: "bg-surface-inset text-ink ring-border-warm",
    help: "Reference data such as boundaries or code lists",
  },
};

const base =
  "inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-semibold tracking-tight ring-1 ring-inset";

export function DataNatureBadge({ nature }: { nature: DataNature }) {
  const s = NATURE_STYLES[nature];
  return (
    <span className={`${base} ${s.className}`} title={s.help}>
      {s.label}
    </span>
  );
}

export function DemoBadge() {
  return (
    <span
      className={`${base} bg-gold-100 uppercase tracking-wide text-gold-800 ring-gold-600/40`}
      title="Synthetic demonstration data. Not real and not official."
    >
      Demo · synthetic
    </span>
  );
}

export function PlaceholderBadge() {
  return (
    <span
      className={`${base} bg-surface-inset uppercase tracking-wide text-ink-muted ring-border-warm`}
      title="This component is a placeholder and displays no data."
    >
      Placeholder
    </span>
  );
}

type Tone = "ok" | "warn" | "error" | "neutral";
const TONES: Record<Tone, string> = {
  ok: "bg-brand-50 text-brand-900 ring-brand-600/30",
  warn: "bg-gold-100 text-gold-800 ring-gold-600/40",
  error: "bg-red-100/85 text-red-950 ring-red-700/30",
  neutral: "bg-surface-inset text-ink ring-border-warm",
};

export function StatusBadge({ tone, children }: { tone: Tone; children: string }) {
  return <span className={`${base} ${TONES[tone]}`}>{children}</span>;
}

export function DataNatureLegend() {
  return (
    <dl className="grid gap-2.5 text-sm">
      {(Object.keys(NATURE_STYLES) as DataNature[]).map((n) => (
        <div key={n} className="flex items-start gap-2.5">
          <dt className="shrink-0">
            <DataNatureBadge nature={n} />
          </dt>
          <dd className="text-ink-muted">{NATURE_STYLES[n].help}</dd>
        </div>
      ))}
      <div className="flex items-start gap-2.5">
        <dt className="shrink-0">
          <DemoBadge />
        </dt>
        <dd className="text-ink-muted">Synthetic data for demonstration; never official</dd>
      </div>
    </dl>
  );
}
