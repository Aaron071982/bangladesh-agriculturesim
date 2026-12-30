"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { useLocale, type MessageKey } from "@/lib/i18n/LocaleContext";
import { NAV_ITEMS, isActive } from "@/lib/navigation";

const NAV_LABELS: Record<string, { label: MessageKey; desc: MessageKey; glyph: string }> = {
  "/": { label: "navOverview", desc: "navOverviewDesc", glyph: "◈" },
  "/map": { label: "navMap", desc: "navMapDesc", glyph: "⌖" },
  "/geography": { label: "navGeography", desc: "navGeographyDesc", glyph: "⊞" },
  "/crops": { label: "navCrops", desc: "navCropsDesc", glyph: "✦" },
  "/economics": { label: "navEconomics", desc: "navEconomicsDesc", glyph: "৳" },
  "/water": { label: "navWater", desc: "navWaterDesc", glyph: "≈" },
  "/food-security": { label: "navFood", desc: "navFoodDesc", glyph: "◧" },
  "/scenarios": { label: "navScenarios", desc: "navScenariosDesc", glyph: "⟁" },
  "/analytics": { label: "navAnalytics", desc: "navAnalyticsDesc", glyph: "◬" },
  "/datasets": { label: "navDatasets", desc: "navDatasetsDesc", glyph: "▤" },
  "/system": { label: "navSystem", desc: "navSystemDesc", glyph: "◉" },
};

export function SideNav() {
  const pathname = usePathname() ?? "/";
  const { t } = useLocale();
  const [openOn, setOpenOn] = useState<string | null>(null);
  const open = openOn === pathname;
  const setOpen = (fn: (v: boolean) => boolean) => setOpenOn(fn(open) ? pathname : null);

  return (
    <>
      <button
        type="button"
        className="no-print fixed right-4 top-3 z-50 rounded-md border border-surface-raised/35 bg-brand-800 px-3 py-1.5 text-sm font-medium text-surface-raised transition-colors hover:bg-brand-700 lg:hidden"
        aria-controls="primary-navigation"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {open ? t("menuClose") : t("menuOpen")}
      </button>
      <nav
        id="primary-navigation"
        aria-label="Primary"
        className={`no-print ${open ? "block" : "hidden"} border-b border-border-warm bg-surface lg:block lg:w-64 lg:shrink-0 lg:border-b-0 lg:border-r`}
      >
        <ul className="space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const active = isActive(pathname, item.href);
            const keys = NAV_LABELS[item.href];
            const label = keys ? t(keys.label) : item.label;
            const desc = keys ? t(keys.desc) : item.description;
            const glyph = keys?.glyph ?? "•";
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`group flex items-start gap-2.5 rounded-lg px-3 py-2.5 transition-all duration-200 ${
                    active
                      ? "bg-brand-800 text-surface-raised"
                      : "text-ink hover:bg-surface-inset"
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded text-xs font-semibold transition-transform duration-200 group-hover:scale-110 ${
                      active
                        ? "bg-brand-700 text-gold-100"
                        : "bg-surface-inset text-brand-800 group-hover:bg-brand-50"
                    }`}
                  >
                    {glyph}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center justify-between gap-2 text-[13.5px] font-semibold leading-snug">
                      <span className="truncate">{label}</span>
                      {item.status === "placeholder" && (
                        <span className="rounded bg-surface-inset px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-ink-muted">
                          {t("plannedTag")}
                        </span>
                      )}
                    </span>
                    <span
                      className={`mt-0.5 block text-[11.5px] leading-tight ${
                        active ? "text-brand-100/85" : "text-ink-muted"
                      }`}
                    >
                      {desc}
                    </span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </>
  );
}
