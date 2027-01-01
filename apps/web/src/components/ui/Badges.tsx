import type { DataNature } from "@/lib/api/schemas";

const NATURE_STYLES: Record<DataNature, { label: string; className: string; help: string }> = {
  observed: {
    label: "Observed",
    className: "bg-emerald-100 text-emerald-900 ring-emerald-300",
    help: "Measured or officially reported values",
  },
  estimated: {
    label: "Estimated",
    className: "bg-sky-100 text-sky-900 ring-sky-300",
    help: "Modelled estimates of past or present values",
  },
  forecast: {
    label: "Forecast",
    className: "bg-violet-100 text-violet-900 ring-violet-300",
    help: "Model projections of future values, with uncertainty",
  },
  scenario: {
    label: "Scenario",
    className: "bg-orange-100 text-orange-900 ring-orange-300",
    help: "Hypothetical outcomes under user-defined assumptions",
  },
  reference: {
    label: "Reference",
    className: "bg-slate-100 text-slate-800 ring-slate-300",
    help: "Reference data such as boundaries or code lists",
  },
};

const base = "inline-flex items-center rounded px-1.5 py-0.5 text-xs font-semibold ring-1 ring-inset";

export function DataNatureBadge({ nature, label }: { nature: DataNature; label?: string }) {
  const s = NATURE_STYLES[nature];
  return (
    <span className={`${base} ${s.className}`} title={s.help}>
      {label ?? s.label}
    </span>
  );
}

export function DemoBadge() {
  return (
    <span
      className={`${base} bg-amber-100 uppercase tracking-wide text-amber-900 ring-amber-400`}
      title="Synthetic demonstration data. Not real and not official."
    >
      Demo · synthetic
    </span>
  );
}

export function PlaceholderBadge() {
  return (
    <span
      className={`${base} bg-slate-200 uppercase tracking-wide text-slate-700 ring-slate-300`}
      title="This component is a placeholder and displays no data."
    >
      Placeholder
    </span>
  );
}

type Tone = "ok" | "warn" | "error" | "neutral";
const TONES: Record<Tone, string> = {
  ok: "bg-emerald-100 text-emerald-900 ring-emerald-300",
  warn: "bg-amber-100 text-amber-900 ring-amber-300",
  error: "bg-red-100 text-red-900 ring-red-300",
  neutral: "bg-slate-100 text-slate-800 ring-slate-300",
};

export function StatusBadge({ tone, children }: { tone: Tone; children: string }) {
  return <span className={`${base} ${TONES[tone]}`}>{children}</span>;
}

export function DataNatureLegend() {
  return (
    <dl className="grid gap-2 text-sm">
      {(Object.keys(NATURE_STYLES) as DataNature[]).map((n) => (
        <div key={n} className="flex items-start gap-2">
          <dt>
            <DataNatureBadge nature={n} />
          </dt>
          <dd className="text-slate-700">{NATURE_STYLES[n].help}</dd>
        </div>
      ))}
      <div className="flex items-start gap-2">
        <dt>
          <DemoBadge />
        </dt>
        <dd className="text-slate-700">Synthetic data for demonstration; never official</dd>
      </div>
    </dl>
  );
}
