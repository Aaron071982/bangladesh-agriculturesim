import Link from "next/link";
import type { ReactNode } from "react";

import { SideNav } from "./SideNav";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#main-content"
        className="sr-only z-50 bg-white px-4 py-2 text-brand-800 focus:not-sr-only focus:fixed focus:left-2 focus:top-2"
      >
        Skip to main content
      </a>
      <header className="sticky top-0 z-30 bg-brand-800 text-white shadow">
        <div className="flex min-h-14 items-center gap-3 py-2 pl-4 pr-28 lg:pr-4">
          <Link href="/" className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="inline-block h-6 w-9 rounded-sm bg-brand-700 ring-1 ring-white/40"
              style={{
                backgroundImage:
                  "radial-gradient(circle at 45% 50%, var(--color-alert-600) 0 32%, transparent 33%)",
              }}
            />
            <span className="leading-tight">
              <span className="block text-sm font-semibold sm:text-base">
                Bangladesh Agricultural Digital Twin
              </span>
              <span className="block text-[11px] text-brand-100">
                Decision-support prototype · not an official government system
              </span>
            </span>
          </Link>
        </div>
      </header>
      <div
        role="note"
        className="border-b border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900"
      >
        <strong>Phase 2 — Engineering Validated.</strong> No agricultural observations are loaded.
        This is not a government-certified or scientifically validated system. Panels marked{" "}
        <em>Placeholder</em> contain no data; records marked <em>DEMO</em> are synthetic.
      </div>
      <div className="flex flex-1 flex-col lg:flex-row">
        <SideNav />
        <main id="main-content" tabIndex={-1} className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
          {children}
        </main>
      </div>
      <footer className="border-t border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
        Every figure must cite its dataset, unit and data nature (observed, estimated, forecast or
        scenario). See <Link className="underline" href="/datasets">Data &amp; provenance</Link>.
      </footer>
    </div>
  );
}
