"use client";

import { BreadcrumbItem, Breadcrumbs } from "@astryxdesign/core/Breadcrumbs";

import { useLocale } from "@/lib/i18n/LocaleContext";

export interface TrailStep {
  code: string | null;
  nameEn: string;
  nameBn?: string | null;
}

/** From the country down to the selected unit. */
export function MapBreadcrumb({
  steps,
  onSelect,
}: {
  steps: TrailStep[];
  onSelect: (code: string | null) => void;
}) {
  const { t, formatPlaceName } = useLocale();
  const last = steps.length - 1;
  return (
    <Breadcrumbs label={t("mapTrail")}>
      {steps.map((step, i) => (
        <BreadcrumbItem
          key={step.code ?? "country"}
          isCurrent={i === last}
          onClick={i === last ? undefined : () => onSelect(step.code)}
        >
          {formatPlaceName(step.nameEn, step.nameBn).label}
        </BreadcrumbItem>
      ))}
    </Breadcrumbs>
  );
}
