import type { ReactNode } from "react";

import type { ApiFailure } from "@/lib/api/client";

import { PlaceholderBadge } from "./Badges";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-border-warm pb-4">
      <div>
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink sm:text-[1.85rem]">
          {title}
        </h1>
        {description && (
          <p className="mt-1.5 max-w-3xl text-sm leading-relaxed text-ink-muted">{description}</p>
        )}
      </div>
      {actions}
    </div>
  );
}

export function Card({
  title,
  badge,
  children,
  className = "",
  headingLevel = 2,
}: {
  title: string;
  badge?: ReactNode;
  children: ReactNode;
  className?: string;
  headingLevel?: 2 | 3;
}) {
  const H = headingLevel === 2 ? "h2" : "h3";
  return (
    <section
      aria-label={title}
      className={`bd-card rounded-xl p-5 ${className}`}
    >
      <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
        <H className="font-display text-[17px] font-semibold text-ink">{title}</H>
        {badge}
      </div>
      {children}
    </section>
  );
}

/**
 * A clearly labelled placeholder. Renders no figures, charts or numbers by design.
 */
export function PlaceholderPanel({
  title,
  plannedPhase,
  description,
  requires,
  className = "",
}: {
  title: string;
  plannedPhase: string;
  description: string;
  requires: string[];
  className?: string;
}) {
  return (
    <Card title={title} badge={<PlaceholderBadge />} className={className}>
      <div
        data-testid="placeholder-panel"
        className="rounded-lg border border-dashed border-border-warm bg-canvas p-4 text-sm text-ink-muted"
      >
        <p>{description}</p>
        <p className="mt-2 font-medium text-ink">Planned for {plannedPhase}. Requires:</p>
        <ul className="mt-1 list-disc pl-5">
          {requires.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-ink-subtle">No data is displayed in this panel.</p>
      </div>
    </Card>
  );
}

export function ErrorNotice({ failure, what }: { failure: ApiFailure; what: string }) {
  return (
    <div role="alert" className="rounded-lg border border-red-300 bg-red-50/90 p-3.5 text-sm text-red-900">
      <p className="font-semibold">Could not load {what}.</p>
      <p className="mt-1">{failure.message}</p>
      <p className="mt-1 font-mono text-xs text-red-800">
        Code: {failure.code}
        {failure.status !== null && ` · HTTP ${failure.status}`}
        {failure.requestId && ` · Request ID ${failure.requestId}`}
      </p>
    </div>
  );
}

export function EmptyNotice({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-lg border border-border-warm bg-surface-inset/70 p-3.5 text-sm text-ink-muted">
      {children}
    </div>
  );
}
