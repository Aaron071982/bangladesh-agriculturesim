"use client";

import type { SimulationOutput } from "@/lib/api/schemas";
import { useLocale } from "@/lib/i18n/LocaleContext";

/** Why districts differ less than they would in reality. Shown wherever districts are compared. */
export function CoefficientNote() {
  const { t } = useLocale();
  return <p className="text-sm text-slate-700">{t("simCoefficientNote")}</p>;
}

/** What the national interval of an all-district run assumes. */
export function CorrelatedErrorsNote() {
  const { t } = useLocale();
  return <p className="text-sm text-slate-700">{t("simCorrelatedNote")}</p>;
}

type Delta = Pick<SimulationOutput, "delta_pct" | "delta_pct_null_reason">;

/** A change in percent as text. A change from zero is not defined, which is not the same as 0%. */
export function useDeltaText(): (delta: Delta) => string {
  const { t } = useLocale();
  return ({ delta_pct: pct, delta_pct_null_reason: reason }) => {
    if (pct !== null) return `${pct > 0 ? "+" : ""}${pct}%`;
    return reason === "baseline_zero" ? t("simUndefinedChange") : "—";
  };
}

export function DeltaText({ delta }: { delta: Delta }) {
  return useDeltaText()(delta);
}
