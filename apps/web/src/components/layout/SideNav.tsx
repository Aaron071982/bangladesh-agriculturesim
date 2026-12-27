"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { NAV_ITEMS, isActive } from "@/lib/navigation";

export function SideNav() {
  const pathname = usePathname() ?? "/";
  // The menu is open only for the path it was opened on, so navigating closes it.
  const [openOn, setOpenOn] = useState<string | null>(null);
  const open = openOn === pathname;
  const setOpen = (fn: (v: boolean) => boolean) => setOpenOn(fn(open) ? pathname : null);

  return (
    <>
      <button
        type="button"
        className="fixed right-4 top-3 z-40 rounded-md border border-white/40 px-3 py-1.5 text-sm font-medium text-white lg:hidden"
        aria-controls="primary-navigation"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {open ? "Close menu" : "Menu"}
      </button>
      <nav
        id="primary-navigation"
        aria-label="Primary"
        className={`${open ? "block" : "hidden"} border-b border-slate-200 bg-white lg:block lg:w-64 lg:shrink-0 lg:border-b-0 lg:border-r`}
      >
        <ul className="space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const active = isActive(pathname, item.href);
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
                    <span>{item.label}</span>
                    {item.status === "placeholder" && (
                      <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-700">
                        Planned
                      </span>
                    )}
                  </span>
                  <span className="block text-xs font-normal text-slate-600">{item.description}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </>
  );
}
