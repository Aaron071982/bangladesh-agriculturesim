"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { useLocale, type MessageKey } from "@/lib/i18n/LocaleContext";
import { NAV_ITEMS, isActive } from "@/lib/navigation";

const NAV_LABELS: Record<string, { label: MessageKey; desc: MessageKey }> = {
  "/": { label: "navOverview", desc: "navOverviewDesc" },
  "/map": { label: "navMap", desc: "navMapDesc" },
  "/geography": { label: "navGeography", desc: "navGeographyDesc" },
  "/crops": { label: "navCrops", desc: "navCropsDesc" },
  "/economics": { label: "navEconomics", desc: "navEconomicsDesc" },
  "/water": { label: "navWater", desc: "navWaterDesc" },
  "/food-security": { label: "navFood", desc: "navFoodDesc" },
  "/scenarios": { label: "navScenarios", desc: "navScenariosDesc" },
  "/analytics": { label: "navAnalytics", desc: "navAnalyticsDesc" },
  "/datasets": { label: "navDatasets", desc: "navDatasetsDesc" },
  "/system": { label: "navSystem", desc: "navSystemDesc" },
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
        className="no-print fixed right-4 top-3 z-50 rounded-md border border-white/40 px-3 py-1.5 text-sm font-medium text-white lg:hidden"
        aria-controls="primary-navigation"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {open ? t("menuClose") : t("menuOpen")}
      </button>
      <nav
        id="primary-navigation"
        aria-label="Primary"
        className={`no-print ${open ? "block" : "hidden"} border-b border-slate-200 bg-white lg:block lg:w-64 lg:shrink-0 lg:border-b-0 lg:border-r`}
      >
        <ul className="space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const active = isActive(pathname, item.href);
            const keys = NAV_LABELS[item.href];
            const label = keys ? t(keys.label) : item.label;
            const desc = keys ? t(keys.desc) : item.description;
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`block rounded-md px-3 py-2 ${
                    active
                      ? "bg-brand-50 font-semibold text-brand-800"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span>{label}</span>
                    {item.status === "placeholder" && (
                      <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-700">
                        {t("plannedTag")}
                      </span>
                    )}
                  </span>
                  <span className="block text-xs font-normal text-slate-600">{desc}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </>
  );
}
